"""
4-Layer Field Validation Engine.
Evaluates the LLM extracted JSON against the schema types and custom rules.
"""

import json
from datetime import datetime
import logging
from typing import Any

from src.models.database import ExtractionSchema

logger = logging.getLogger(__name__)


class ValidationError:
    """DTO for a single validation failure."""
    def __init__(self, fields: list[str], message: str):
        self.fields = fields
        self.message = message
        
    def to_dict(self) -> dict:
        return {"fields": self.fields, "message": self.message}


class FieldValidator:
    """
    Validates the structure and logical rules of extracted fields.
    
    Layers:
    1. Type validation (Dates, Numbers, Booleans)
    2. Required field presence
    3. Cross-field logical rules (via schema)
    """

    @classmethod
    def validate(
        cls, 
        extracted_data: dict[str, Any], 
        schema: ExtractionSchema
    ) -> tuple[bool, list[dict]]:
        """
        Validate extracted data against the schema definition and rules.
        
        Args:
            extracted_data: Raw parsed JSON from the LLM
            schema: Database ExtractionSchema object
            
        Returns:
            Tuple: (Passed Validation Boolean, List of Error Dictionaries)
        """
        errors = []
        
        # Parse schema definition (stored as string/text in SQLite)
        if isinstance(schema.schema_definition, str):
            schema_def = json.loads(schema.schema_definition)
        else:
            schema_def = schema.schema_definition
            
        fields_def = schema_def.get("fields", [])

        # 1. Type & Required Validation
        for field in fields_def:
            name = field.get("name")
            f_type = field.get("type", "string")
            required = field.get("required", False)
            
            # The LLM is instructed to return objects with "value" and "confidence"
            # Fast fallback if flat JSON is returned instead of nested structure
            raw_field = extracted_data.get(name)
            
            if isinstance(raw_field, dict) and "value" in raw_field:
                val = raw_field["value"]
            else:
                val = raw_field  # Handle flat JSON gracefully

            # Required check
            if required and (val is None or str(val).strip() == ""):
                errors.append(ValidationError([name], f"Required field '{name}' is missing or empty."))
                continue
                
            if val is None:
                continue
                
            # Type Checks
            if f_type == "date":
                # Ensure it looks like YYYY-MM-DD
                try:
                    datetime.strptime(str(val).split("T")[0], "%Y-%m-%d")
                except ValueError:
                    errors.append(ValidationError([name], f"Field '{name}' is not a valid date format (Expected YYYY-MM-DD)."))
                    
            elif f_type == "number":
                try:
                    float(str(val).replace(",", ""))
                except ValueError:
                    errors.append(ValidationError([name], f"Field '{name}' is not a valid number."))
                    
            elif f_type == "boolean":
                if str(val).lower() not in ["true", "false", "1", "0", "yes", "no"]:
                    errors.append(ValidationError([name], f"Field '{name}' is not a valid boolean (true/false)."))
                    
            elif f_type == "string[]":
                if not isinstance(val, list):
                    errors.append(ValidationError([name], f"Field '{name}' expects a list of strings."))

        # 2. Cross-Field Logical Rules
        rule_errors = cls._validate_rules(extracted_data, schema.validation_rules)
        errors.extend(rule_errors)

        validation_passed = len(errors) == 0
        return validation_passed, [e.to_dict() for e in errors]

    @classmethod
    def _validate_rules(cls, data: dict, rules: Any) -> list[ValidationError]:
        """Evaluate custom JSON logic rules. Only basic operator parsing is supported out of the box."""
        errors = []
        
        if not rules:
            return errors
            
        if isinstance(rules, str):
            try:
                rules = json.loads(rules)
            except:
                return []
                
        # rules is expected to be a list of dicts: 
        # [{"rule": "A < B", "fields": ["A", "B"], "message": "error msg"}]
        for rule in rules:
            rule_str = rule.get("rule", "")
            fields = rule.get("fields", [])
            msg = rule.get("message", "Validation rule failed.")
            
            # Very basic evaluation parsing for demo rules
            # "effective_date < termination_date"
            if "<=" in rule_str and len(fields) == 2:
                v1, v2 = cls._get_val(data, fields[0]), cls._get_val(data, fields[1])
                if v1 and v2 and v1 > v2:
                    errors.append(ValidationError(fields, msg))
            elif "<" in rule_str and len(fields) == 2:
                v1, v2 = cls._get_val(data, fields[0]), cls._get_val(data, fields[1])
                if v1 and v2 and v1 >= v2:
                    errors.append(ValidationError(fields, msg))
            # "subtotal + tax ≈ total" (Special rule)
            elif "≈" in rule_str and "+" in rule_str and len(fields) >= 3:
                sub, tax, total = cls._get_num(data, fields[0]), cls._get_num(data, fields[1]), cls._get_num(data, fields[2])
                if sub is not None and tax is not None and total is not None:
                    # Allow 1% tolerance for floating point / rounding errors
                    if abs((sub + tax) - total) > 0.01 * total + 0.05:
                        errors.append(ValidationError(fields, msg))
        
        return errors

    @staticmethod
    def _get_val(data: dict, field_name: str) -> Any:
        # Extract primitive value from potentially nested dict
        val = data.get(field_name)
        if isinstance(val, dict) and "value" in val:
            return val["value"]
        return val

    @classmethod
    def _get_num(cls, data: dict, field_name: str) -> float | None:
        val = cls._get_val(data, field_name)
        if val is None:
            return None
        try:
            return float(str(val).replace(",", "").replace("$", ""))
        except ValueError:
            return None
