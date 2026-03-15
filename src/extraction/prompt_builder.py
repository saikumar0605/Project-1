"""
Prompt builder with few-shot examples for common document types.
Few-shot examples improve extraction accuracy by 10-15% over zero-shot.

Supports dynamic examples from the TrainingSample table (corrections and
manual samples) with graceful fallback to hardcoded examples.
"""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Few-shot examples keyed by document_type (lowercase).
# Each example uses EXACT schema field names and "N/A" for missing values.
# ---------------------------------------------------------------------------

_FEW_SHOT: dict[str, str] = {
    "invoice": """
### EXAMPLE 1
Document text:
\"\"\"
INVOICE

Invoice Number: INV-2024-0042
Date: January 15, 2024

From:
Pinnacle Consulting Group
123 Business Ave, Suite 400
New York, NY 10001

Bill To:
Acme Corporation
Attn: Accounts Payable
456 Commerce St, Chicago, IL 60601

Description                  Qty    Rate       Amount
Strategic Consulting          40   $62.50    $2,500.00

                              Subtotal:     $2,500.00
                              Tax (10%):      $250.00
                              Total Due:    $2,750.00

Payment Due: February 14, 2024
Payment Terms: Net 30
\"\"\"

Correct JSON output:
{"invoice_number": "INV-2024-0042", "invoice_date": "2024-01-15", "vendor_name": "Pinnacle Consulting Group", "client_name": "Acme Corporation", "subtotal": 2500.00, "tax_amount": 250.00, "total_amount": 2750.00, "due_date": "2024-02-14", "currency": "USD"}

### EXAMPLE 2
Document text:
\"\"\"
TAX INVOICE

Supplier: TechSupply Ltd | ABN 12 345 678 901
Customer: Beta Industries Pty Ltd

Invoice No: TS-9901
Date: 22 March 2024

Items:
  5 x Ergonomic Laptop Stand @ $89.00 each = $445.00

GST (10%): $44.50
TOTAL (incl. GST): $489.50
\"\"\"

Correct JSON output:
{"invoice_number": "TS-9901", "invoice_date": "2024-03-22", "vendor_name": "TechSupply Ltd", "client_name": "Beta Industries Pty Ltd", "subtotal": 445.00, "tax_amount": 44.50, "total_amount": 489.50, "due_date": "N/A", "currency": "AUD"}
""",

    "contract": """
### EXAMPLE 1
Document text:
\"\"\"
SERVICE AGREEMENT

This Service Agreement ("Agreement") is entered into as of March 1, 2024
("Effective Date") by and between:

Party A: Alpha Corp, a Delaware corporation ("Client")
Party B: Beta Services LLC, a California limited liability company ("Provider")

1. TERM
   This Agreement shall commence on the Effective Date and continue through
   February 28, 2025, unless terminated earlier in accordance with Section 8.

2. COMPENSATION
   Client shall pay Provider a total fee of $120,000.00 USD, payable in
   twelve (12) equal monthly installments of $10,000.00.

9. GOVERNING LAW
   This Agreement shall be governed by the laws of the State of Delaware.
\"\"\"

Correct JSON output:
{"contract_title": "SERVICE AGREEMENT", "effective_date": "2024-03-01", "termination_date": "2025-02-28", "party_one": "Alpha Corp", "party_two": "Beta Services LLC", "contract_value": 120000.00, "currency": "USD", "governing_law": "State of Delaware"}

### EXAMPLE 2
Document text:
\"\"\"
NON-DISCLOSURE AGREEMENT (NDA)

Effective Date: June 1, 2024

This Non-Disclosure Agreement is entered into between:

Disclosing Party: Innovate Inc., registered in England and Wales
Receiving Party: Consult Group Ltd., registered in England and Wales

1. PURPOSE
   The Receiving Party wishes to receive certain confidential information
   relating to the Disclosing Party's upcoming product launch.

2. DURATION
   This Agreement shall remain in effect for a period of 3 years from
   the Effective Date.

3. NO COMPENSATION
   No fees or compensation are associated with this Agreement.
\"\"\"

Correct JSON output:
{"contract_title": "NON-DISCLOSURE AGREEMENT (NDA)", "effective_date": "2024-06-01", "termination_date": "N/A", "party_one": "Innovate Inc.", "party_two": "Consult Group Ltd.", "contract_value": "N/A", "currency": "N/A", "governing_law": "N/A"}
""",

    "resume": """
### EXAMPLE 1
Document text:
\"\"\"
JOHN SMITH
john.smith@email.com | +1 (555) 123-4567 | San Francisco, CA

PROFESSIONAL SUMMARY
Experienced software engineer with 6+ years building scalable backend systems.

EXPERIENCE
Senior Software Engineer — Google, Mountain View, CA
June 2020 – Present
- Led migration of payment service to microservices architecture
- Reduced API latency by 40% through caching optimizations

Software Engineer — Stripe, San Francisco, CA
July 2018 – May 2020
- Built real-time fraud detection pipeline processing 10M+ events/day

EDUCATION
Bachelor of Science in Computer Science
Massachusetts Institute of Technology (MIT), 2018

SKILLS
Python, Go, Java, Kubernetes, PostgreSQL, Redis, gRPC, Terraform
\"\"\"

Correct JSON output:
{"full_name": "John Smith", "email": "john.smith@email.com", "phone": "+1 (555) 123-4567", "location": "San Francisco, CA", "current_title": "Senior Software Engineer", "current_employer": "Google", "education_degree": "Bachelor of Science in Computer Science", "education_institution": "Massachusetts Institute of Technology (MIT)", "graduation_year": "2018", "skills": ["Python", "Go", "Java", "Kubernetes", "PostgreSQL", "Redis", "gRPC", "Terraform"]}

### EXAMPLE 2
Document text:
\"\"\"
Priya Sharma
priya.sharma@outlook.com
Bangalore, India

ABOUT ME
Recent graduate passionate about data science and machine learning.

EDUCATION
M.Tech in Artificial Intelligence
Indian Institute of Science (IISc), Bangalore — 2024

B.Tech in Computer Science and Engineering
NIT Surathkal — 2022

PROJECTS
- Built a sentiment analysis model using BERT (accuracy: 94%)
- Developed a recommendation engine for an e-commerce startup

TECHNICAL SKILLS
Python, TensorFlow, PyTorch, Scikit-Learn, SQL, Pandas, NumPy, Docker
\"\"\"

Correct JSON output:
{"full_name": "Priya Sharma", "email": "priya.sharma@outlook.com", "phone": "N/A", "location": "Bangalore, India", "current_title": "N/A", "current_employer": "N/A", "education_degree": "M.Tech in Artificial Intelligence", "education_institution": "Indian Institute of Science (IISc)", "graduation_year": "2024", "skills": ["Python", "TensorFlow", "PyTorch", "Scikit-Learn", "SQL", "Pandas", "NumPy", "Docker"]}
""",

    "medical_record": """
### EXAMPLE 1
Document text:
\"\"\"
PATIENT VISIT SUMMARY

Patient Name: Jane Doe
Date of Birth: June 15, 1985
Medical Record Number: MRN-10042

Visit Date: February 20, 2024
Attending Physician: Dr. Robert Smith, MD — Internal Medicine

Chief Complaint: Elevated blood pressure during routine check-up.

Assessment & Diagnosis:
  Primary: Essential (Primary) Hypertension — ICD-10: I10

Plan:
  - Start Lisinopril 10mg daily
  - Low-sodium diet counseling
  - Follow-up in 4 weeks for BP re-check
\"\"\"

Correct JSON output:
{"patient_name": "Jane Doe", "date_of_birth": "1985-06-15", "mrn": "MRN-10042", "visit_date": "2024-02-20", "physician": "Dr. Robert Smith", "diagnosis": "Essential (Primary) Hypertension", "icd_code": "I10", "medications": ["Lisinopril 10mg daily"]}

### EXAMPLE 2
Document text:
\"\"\"
DISCHARGE SUMMARY

Patient: Raj Patel
DOB: 12/03/1970
MRN: 55892

Admission Date: 2024-01-10
Discharge Date: 2024-01-14
Attending: Dr. Maria Chen, MD

Discharge Diagnosis:
  Acute appendicitis, status post laparoscopic appendectomy

Medications at Discharge:
  1. Amoxicillin-Clavulanate 875mg BID x 7 days
  2. Ibuprofen 400mg every 6 hours as needed for pain
  3. Omeprazole 20mg daily
\"\"\"

Correct JSON output:
{"patient_name": "Raj Patel", "date_of_birth": "1970-12-03", "mrn": "55892", "visit_date": "2024-01-10", "physician": "Dr. Maria Chen", "diagnosis": "Acute appendicitis, status post laparoscopic appendectomy", "icd_code": "N/A", "medications": ["Amoxicillin-Clavulanate 875mg BID x 7 days", "Ibuprofen 400mg every 6 hours as needed for pain", "Omeprazole 20mg daily"]}
""",
}

_DEFAULT_EXAMPLE = """
### EXAMPLE
Document text:
\"\"\"
Company: Acme Corp
Date: January 10, 2024
Reference: REF-001
Total Amount: $500.00
\"\"\"

Correct JSON output:
{"company": "Acme Corp", "date": "2024-01-10", "reference": "REF-001", "amount": 500.00}
"""


class PromptBuilder:
    """Builds extraction prompts injecting schema + few-shot examples."""

    # 6 000 chars ≈ 1 500 tokens — captures full single-page documents
    # (e.g. resumes at ~4 200 chars) while staying fast on Groq.
    _MAX_DOC_CHARS = 6_000

    @staticmethod
    def build_auto_prompt(markdown_text: str) -> tuple[str, str]:
        """
        Build a prompt for auto-extraction mode (no predefined schema).
        The LLM decides what fields to extract based on document content.

        Returns:
            (system_message, user_message) tuple.
        """
        if len(markdown_text) > PromptBuilder._MAX_DOC_CHARS:
            markdown_text = (
                markdown_text[: PromptBuilder._MAX_DOC_CHARS]
                + "\n\n... [document truncated for length]"
            )

        system_message = """You are a precise data extraction AI. Your job is to read a document, automatically detect its type, and extract ALL key information into a structured JSON object.

## RULES
1. Return ONLY a valid JSON object. No markdown fences, no explanation, no extra text.
2. Automatically detect the document type (e.g. resume, invoice, contract, receipt, medical record, report, letter, etc.).
3. Include a "_document_type" field with the detected type.
4. Extract EVERY piece of meaningful information from the document as flat key-value pairs.
5. Use clear, descriptive snake_case field names (e.g. "full_name", "invoice_number", "total_amount").
6. Dates MUST be formatted as YYYY-MM-DD (e.g. "2024-03-22").
7. Numbers MUST be plain numbers without currency symbols or commas (e.g. 2500.00, not "$2,500.00").
8. For lists of items (skills, medications, line items, etc.), use JSON arrays of strings.
9. For string fields, extract the value exactly as written in the document. Do not paraphrase.
10. If a value is genuinely not present, omit the field entirely (do NOT include "N/A" fields).

## EXAMPLES

### EXAMPLE 1 — Resume
Document text:
\"\"\"
JOHN SMITH
john.smith@email.com | +1 (555) 123-4567 | San Francisco, CA

EXPERIENCE
Senior Software Engineer — Google, 2020–Present
Software Engineer — Stripe, 2018–2020

EDUCATION
BS Computer Science, MIT, 2018

SKILLS: Python, Go, Kubernetes
\"\"\"

Correct JSON output:
{"_document_type": "resume", "full_name": "John Smith", "email": "john.smith@email.com", "phone": "+1 (555) 123-4567", "location": "San Francisco, CA", "current_title": "Senior Software Engineer", "current_employer": "Google", "previous_title": "Software Engineer", "previous_employer": "Stripe", "education_degree": "BS Computer Science", "education_institution": "MIT", "graduation_year": "2018", "skills": ["Python", "Go", "Kubernetes"]}

### EXAMPLE 2 — Invoice
Document text:
\"\"\"
INVOICE #INV-2024-042
Date: Jan 15, 2024
From: Acme Corp
To: Beta Industries
Total: $2,750.00 (incl. 10% tax)
Due: Feb 14, 2024
\"\"\"

Correct JSON output:
{"_document_type": "invoice", "invoice_number": "INV-2024-042", "invoice_date": "2024-01-15", "vendor_name": "Acme Corp", "client_name": "Beta Industries", "total_amount": 2750.00, "tax_percentage": 10, "due_date": "2024-02-14"}"""

        user_message = f"""Read this document carefully. Detect its type and extract ALL key information as a flat JSON object. Return ONLY the JSON.

## DOCUMENT
{markdown_text}"""

        return system_message, user_message

    @staticmethod
    def build_prompt(
        schema_def: dict[str, Any],
        markdown_text: str,
        document_type: str = "",
        dynamic_examples: list[dict] | None = None,
    ) -> tuple[str, str]:
        """
        Build an extraction prompt split into (system_message, user_message).

        Splitting into system + user lets the LLM KV-cache the system message
        (schema + rules + examples) across requests for the same document type.

        Args:
            dynamic_examples: Optional list of dicts with ``input_text`` and
                ``expected_output`` keys (from TrainingSample table).  When
                provided, these replace the hardcoded examples for that type.

        Returns:
            (system_message, user_message) tuple.
        """
        if dynamic_examples:
            examples = PromptBuilder._format_dynamic_examples(dynamic_examples)
        else:
            hardcoded = _FEW_SHOT.get(document_type.lower())
            if hardcoded and PromptBuilder._example_matches_schema(hardcoded, schema_def):
                examples = hardcoded
            else:
                # Schema field names don't match hardcoded example — generate
                # a template example so the LLM sees the correct field names.
                examples = PromptBuilder._generate_schema_example(schema_def)

        # Truncate long documents to stay within token budget
        if len(markdown_text) > PromptBuilder._MAX_DOC_CHARS:
            markdown_text = (
                markdown_text[: PromptBuilder._MAX_DOC_CHARS]
                + "\n\n... [document truncated for length]"
            )

        system_message = f"""You are a precise data extraction AI. Your job is to read a document and extract specific fields into a JSON object.

## EXTRACTION SCHEMA
The JSON object you return MUST use exactly these field names:
{json.dumps(schema_def, indent=2)}

## RULES
1. Return ONLY a valid JSON object. No markdown fences, no explanation, no extra text.
2. The keys in your JSON MUST exactly match the field names listed in the schema above. Do NOT rename, merge, or invent new keys.
3. If a field's value is not found anywhere in the document, use the string "N/A" for that field.
4. Dates MUST be formatted as YYYY-MM-DD (e.g. "2024-03-22").
5. Numbers MUST be plain numbers without currency symbols or commas (e.g. 2500.00, not "$2,500.00").
6. Array fields (type "string[]") MUST be JSON arrays of strings (e.g. ["item1", "item2"]).
7. For string fields, extract the value exactly as written in the document. Do not paraphrase.

## EXAMPLES
Study these examples carefully. Notice how each JSON uses the exact schema field names.
{examples}"""

        user_message = f"""Extract the fields from this document. Return ONLY the JSON object using the exact field names from the schema.

## DOCUMENT
{markdown_text}"""

        return system_message, user_message

    @staticmethod
    def _format_dynamic_examples(samples: list[dict]) -> str:
        """Format TrainingSample records into numbered few-shot example blocks."""
        parts: list[str] = []
        for i, sample in enumerate(samples, 1):
            input_text = sample.get("input_text", "")
            expected = sample.get("expected_output", {})
            if isinstance(expected, str):
                expected_json = expected
            else:
                expected_json = json.dumps(expected, ensure_ascii=False)
            parts.append(
                f'### EXAMPLE {i}\n'
                f'Document text:\n"""\n{input_text[:2000]}\n"""\n\n'
                f'Correct JSON output:\n{expected_json}'
            )
        return "\n\n".join(parts)

    @staticmethod
    async def fetch_dynamic_examples(
        document_type: str, max_examples: int = 2
    ) -> list[dict] | None:
        """
        Fetch high-quality training samples to use as few-shot examples.

        Prefers human corrections and manual samples, ordered by quality.
        Returns None if no suitable samples exist (caller falls back to
        hardcoded examples).  Never raises — extraction must not be blocked.
        """
        try:
            from sqlalchemy.future import select
            from src.models.database import TrainingSample, async_session_maker

            async with async_session_maker() as session:
                query = (
                    select(TrainingSample)
                    .where(
                        TrainingSample.document_type == document_type,
                        TrainingSample.is_active.is_(True),
                        TrainingSample.is_test_set.is_(False),
                        TrainingSample.source.in_(("correction", "manual")),
                    )
                    .order_by(
                        TrainingSample.quality_score.desc().nullslast(),
                        TrainingSample.created_at.desc(),
                    )
                    .limit(max_examples)
                )
                result = await session.execute(query)
                samples = result.scalars().all()

            if not samples:
                return None

            return [
                {
                    "input_text": s.input_text,
                    "expected_output": s.expected_output,
                }
                for s in samples
            ]

        except Exception:
            logger.debug("Could not fetch dynamic examples, using hardcoded", exc_info=True)
            return None

    @staticmethod
    def _example_matches_schema(example_text: str, schema_def: dict) -> bool:
        """Check if a hardcoded example's field names overlap with the schema."""
        schema_fields = {
            f["name"] for f in schema_def.get("fields", []) if f.get("name")
        }
        if not schema_fields:
            return True  # No fields to compare against

        # Extract field names from the JSON in the example text
        import re
        example_fields: set[str] = set()
        for match in re.finditer(r'"([^"]+)":\s*(?:"[^"]*"|[\d.]+|\[|null|"N/A")', example_text):
            example_fields.add(match.group(1))

        if not example_fields:
            return False

        overlap = schema_fields & example_fields
        # Require at least 50% of schema fields to appear in the example
        return len(overlap) >= len(schema_fields) * 0.5

    @staticmethod
    def _generate_schema_example(schema_def: dict) -> str:
        """Generate a synthetic example using the schema's exact field names."""
        fields = schema_def.get("fields", [])
        if not fields:
            return _DEFAULT_EXAMPLE

        # Build a placeholder JSON using the schema's field names and types
        placeholder: dict[str, Any] = {}
        for f in fields:
            name = f.get("name")
            if not name:
                continue
            ftype = f.get("type", "string")
            desc = f.get("description", name.replace("_", " ").title())

            if ftype == "number":
                placeholder[name] = 0.0
            elif ftype == "date":
                placeholder[name] = "YYYY-MM-DD"
            elif ftype == "boolean":
                placeholder[name] = True
            elif ftype.endswith("[]"):
                placeholder[name] = ["item1", "item2"]
            else:
                placeholder[name] = f"<{desc}>"

        example_json = json.dumps(placeholder, indent=2, ensure_ascii=False)

        return (
            f"### EXAMPLE\n"
            f"For a document of this type, your output MUST look like this "
            f"(with real values from the document replacing the placeholders):\n\n"
            f"```\n{example_json}\n```\n\n"
            f"Replace each placeholder with the actual value found in the document. "
            f'Use "N/A" for any field whose value is not found.'
        )
