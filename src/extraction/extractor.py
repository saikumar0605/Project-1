"""
Async extraction engine using Groq cloud LLM.
"""

import json
import logging
import time
from typing import Any

from src.config import get_settings
from src.models.database import ExtractionSchema
from src.serving.model_router import get_model_router
from .prompt_builder import PromptBuilder
from .json_parser import JSONParser

logger = logging.getLogger(__name__)
settings = get_settings()


class ExtractorEngine:
    """
    Stateless async extraction engine.

    Usage:
        engine = ExtractorEngine()
        result = await engine.extract(markdown_text, schema)
    """

    async def extract(
        self, docling_markdown: str, schema: ExtractionSchema
    ) -> dict[str, Any]:
        """
        Run the full extraction pipeline.

        Args:
            docling_markdown: Document text parsed by Docling (Markdown format).
            schema: Database ExtractionSchema ORM object.

        Returns:
            Result dict with keys: fields, overall_confidence, model_version,
            processing_time_ms, status, cost_usd, tokens_used, backend.
        """
        start_time = time.time()
        router = get_model_router()
        active_model = router.active_model
        backend = router.backend  # Use the router's actual backend, not the stale .env value

        logger.info(f"Starting extraction via {backend}/{active_model}")

        try:
            # Parse schema definition (stored as JSON string in SQLite)
            if isinstance(schema.schema_definition, str):
                schema_def = json.loads(schema.schema_definition)
            else:
                schema_def = schema.schema_definition

            # Auto-extract mode: schema has no predefined fields
            is_auto = not schema_def.get("fields")

            if is_auto:
                # Auto mode — LLM decides what to extract
                system_msg, user_msg = PromptBuilder.build_auto_prompt(docling_markdown)
                # Use a generic JSON schema (just require a JSON object)
                json_schema = {"type": "object"}
            else:
                # Schema-driven mode — extract only predefined fields
                dynamic_examples = await PromptBuilder.fetch_dynamic_examples(
                    schema.document_type
                )
                system_msg, user_msg = PromptBuilder.build_prompt(
                    schema_def, docling_markdown, schema.document_type,
                    dynamic_examples=dynamic_examples,
                )
                json_schema = self._build_json_schema(schema_def)

            # Call the LLM — system message is cached across same-schema requests
            llm_response = await router.complete(user_msg, json_schema, system=system_msg)
            logger.info(f"LLM raw response:\n{llm_response.text[:1000]}")

            # Parse and repair JSON
            parsed_data = JSONParser.parse(llm_response.text)
            logger.info(f"Parsed keys from LLM: {list(parsed_data.keys())}")

            if is_auto:
                # Auto mode: keep all fields the LLM returned (no normalization)
                # Remove internal _document_type field from output
                detected_type = parsed_data.pop("_document_type", None)
                if detected_type:
                    logger.info(f"Auto-detected document type: {detected_type}")
            else:
                # Schema mode: enforce schema field names
                parsed_data = self._normalize_to_schema(parsed_data, schema_def)
            logger.info(f"After processing: {parsed_data}")

            processing_time = int((time.time() - start_time) * 1000)
            status = "completed" if parsed_data else "failed"

            overall_confidence = self._calculate_confidence(
                parsed_data, schema_def, llm_response.logprobs,
            )

            # Wrap each field with per-field confidence
            fields_with_confidence = self._wrap_fields_with_confidence(
                parsed_data, schema_def, overall_confidence, llm_response.logprobs,
            )

            return {
                "fields": fields_with_confidence,
                "overall_confidence": overall_confidence,
                "model_version": f"{backend}/{active_model}",
                "processing_time_ms": processing_time,
                "status": status,
                "cost_usd": llm_response.cost_usd,
                "tokens_used": llm_response.tokens_used,
                "backend": backend,
            }

        except Exception as e:
            logger.error(f"Extraction failed: {e}", exc_info=True)
            processing_time = int((time.time() - start_time) * 1000)
            return {
                "fields": {},
                "overall_confidence": 0.0,
                "model_version": f"{backend}/{active_model}",
                "processing_time_ms": processing_time,
                "status": "failed",
                "cost_usd": 0.0,
                "tokens_used": 0,
                "backend": backend,
            }

    def _calculate_confidence(
        self,
        parsed_data: dict[str, Any],
        schema_def: dict,
        logprobs: list[dict] | None = None,
    ) -> float:
        """
        Multi-signal confidence score.

        Combines three signals:
          - fill_score  (40%): weighted fill rate (required fields count 2x)
          - validation_score (30%): % of filled fields passing type checks
          - logprob_score (30%): mean token probability from LLM logprobs,
            or falls back to fill_score when logprobs unavailable

        Returns a score between 0.0 and 1.0.
        """
        if not parsed_data:
            return 0.0

        fields_def = schema_def.get("fields", [])

        if not fields_def:
            filled = sum(1 for v in parsed_data.values() if v is not None)
            return round(filled / max(len(parsed_data), 1), 2)

        # ── Signal 1: Fill score (weighted) ──────────────────────────────
        required_filled = 0
        optional_filled = 0
        total_required = 0
        total_optional = 0

        for f in fields_def:
            name = f.get("name")
            is_required = f.get("required", False)
            val = parsed_data.get(name)
            has_value = val is not None and str(val).strip() not in ("", "null", "None", "N/A")

            if is_required:
                total_required += 1
                if has_value:
                    required_filled += 1
            else:
                total_optional += 1
                if has_value:
                    optional_filled += 1

        denom = total_required * 2 + total_optional
        fill_score = (required_filled * 2 + optional_filled) / denom if denom else 1.0

        # ── Signal 2: Validation score (type checks) ─────────────────────
        validation_score = self._validation_score(parsed_data, fields_def)

        # ── Signal 3: Logprob score ──────────────────────────────────────
        logprob_score = self._logprob_score(logprobs) if logprobs else fill_score

        score = fill_score * 0.4 + validation_score * 0.3 + logprob_score * 0.3
        return round(score, 2)

    @staticmethod
    def _validation_score(parsed_data: dict[str, Any], fields_def: list[dict]) -> float:
        """Fraction of filled fields whose value passes basic type validation."""
        checked = 0
        passed = 0
        for f in fields_def:
            name = f.get("name")
            ftype = f.get("type", "string")
            val = parsed_data.get(name)
            if val is None or str(val).strip() in ("", "null", "None", "N/A"):
                continue
            checked += 1
            if ftype == "number":
                try:
                    float(val)
                    passed += 1
                except (ValueError, TypeError):
                    pass
            elif ftype == "date":
                passed += 1 if isinstance(val, str) and len(val) >= 8 else 0
            elif ftype.endswith("[]"):
                passed += 1 if isinstance(val, list) else 0
            else:
                passed += 1  # string/boolean — always valid if non-empty
        return passed / max(checked, 1)

    @staticmethod
    def _logprob_score(logprobs: list[dict]) -> float:
        """Convert mean log-probability to a 0-1 confidence score."""
        import math
        if not logprobs:
            return 0.5
        total = sum(lp.get("logprob", 0.0) for lp in logprobs)
        mean_logprob = total / len(logprobs)
        return min(max(math.exp(mean_logprob), 0.0), 1.0)

    def _wrap_fields_with_confidence(
        self,
        parsed_data: dict[str, Any],
        schema_def: dict,
        overall_confidence: float,
        logprobs: list[dict] | None = None,
    ) -> dict[str, dict[str, Any]]:
        """
        Wrap each field value with per-field confidence.

        Returns: {"field_name": {"value": ..., "confidence": 0.85}, ...}
        """
        fields_def = schema_def.get("fields", [])
        field_types = {f["name"]: f.get("type", "string") for f in fields_def if f.get("name")}

        logprob_score = self._logprob_score(logprobs) if logprobs else None

        result: dict[str, dict[str, Any]] = {}
        for name, val in parsed_data.items():
            has_value = val is not None and str(val).strip() not in ("", "null", "None", "N/A")

            if not has_value:
                result[name] = {"value": val, "confidence": 0.0}
                continue

            # Type validation for this specific field
            ftype = field_types.get(name, "string")
            type_ok = self._check_field_type(val, ftype)

            # Per-field confidence: type validation × logprob signal
            if type_ok:
                base = logprob_score if logprob_score is not None else overall_confidence
                field_conf = round(min(base, 1.0), 2)
            else:
                # Penalize type mismatch
                base = logprob_score if logprob_score is not None else overall_confidence
                field_conf = round(max(base * 0.5, 0.0), 2)

            result[name] = {"value": val, "confidence": field_conf}

        return result

    @staticmethod
    def _check_field_type(val: Any, ftype: str) -> bool:
        """Check if a value matches its expected type."""
        if ftype == "number":
            try:
                float(val)
                return True
            except (ValueError, TypeError):
                return False
        elif ftype == "date":
            return isinstance(val, str) and len(val) >= 8
        elif ftype.endswith("[]"):
            return isinstance(val, list)
        return True  # string/boolean — always valid if non-empty

    @staticmethod
    def _normalize_to_schema(parsed_data: dict[str, Any], schema_def: dict) -> dict[str, Any]:
        """
        Enforce schema field names on LLM output.
        - Keep only fields defined in the schema
        - Fill missing schema fields with null
        - Discard any extra fields the LLM invented
        """
        if not parsed_data:
            return parsed_data

        fields_def = schema_def.get("fields", [])
        if not fields_def:
            return parsed_data

        schema_names = [f["name"] for f in fields_def if f.get("name")]
        normalized: dict[str, Any] = {}
        for name in schema_names:
            normalized[name] = parsed_data.get(name)  # null if LLM skipped it
        return normalized

    @staticmethod
    def _build_json_schema(schema_def: dict) -> dict:
        """
        Convert our internal schema_def ({"fields": [...]}) to JSON Schema (draft-07).
        The LLM's `format` parameter requires proper JSON Schema, not our custom format.
        """
        _type_map = {
            "string":  "string",
            "date":    "string",   # JSON Schema has no date type; treated as string
            "number":  "number",
            "boolean": "boolean",
        }

        properties: dict[str, Any] = {}
        required: list[str] = []

        for field in schema_def.get("fields", []):
            name = field.get("name")
            if not name:
                continue

            field_type = field.get("type", "string")
            description = field.get("description", "")

            if field_type.endswith("[]"):
                base_type = field_type[:-2]
                prop: dict[str, Any] = {
                    "type": "array",
                    "items": {"type": _type_map.get(base_type, "string")},
                }
            else:
                prop = {"type": _type_map.get(field_type, "string")}

            if description:
                prop["description"] = description

            properties[name] = prop

            if field.get("required", False):
                required.append(name)

        json_schema: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            json_schema["required"] = required
        return json_schema