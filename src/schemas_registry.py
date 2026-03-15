"""
Single source of truth for all extraction schema definitions.

Imported by both main.py (startup seeding) and scripts/seed_schemas.py.
Field names here MUST match the few-shot examples in prompt_builder.py.
"""

DEFAULT_SCHEMAS: list[dict] = [
    {
        "document_type": "invoice",
        "display_name": "Invoice",
        "schema_definition": {
            "fields": [
                {"name": "invoice_number",  "type": "string", "description": "Invoice ID or number",            "required": True},
                {"name": "invoice_date",    "type": "date",   "description": "Date of invoice (YYYY-MM-DD)",    "required": True},
                {"name": "vendor_name",     "type": "string", "description": "Name of the issuing company",     "required": False},
                {"name": "client_name",     "type": "string", "description": "Name of the billed client",       "required": True},
                {"name": "subtotal",        "type": "number", "description": "Pre-tax subtotal",                "required": False},
                {"name": "tax_amount",      "type": "number", "description": "Tax or VAT amount",               "required": False},
                {"name": "total_amount",    "type": "number", "description": "Total amount due",                "required": True},
                {"name": "due_date",        "type": "date",   "description": "Payment due date (YYYY-MM-DD)",   "required": False},
                {"name": "currency",        "type": "string", "description": "Currency code (USD, EUR, GBP)",   "required": False},
            ]
        },
        "extraction_prompt": "Extract all invoice fields including number, dates, parties, and amounts.",
        "validation_rules": [
            {
                "rule": "subtotal + tax_amount ≈ total_amount",
                "fields": ["subtotal", "tax_amount", "total_amount"],
                "message": "Subtotal + tax does not equal total amount",
            }
        ],
    },
    {
        "document_type": "contract",
        "display_name": "Contract / Agreement",
        "schema_definition": {
            "fields": [
                {"name": "contract_title",   "type": "string", "description": "Title of the contract",            "required": False},
                {"name": "effective_date",   "type": "date",   "description": "Contract start date (YYYY-MM-DD)", "required": True},
                {"name": "termination_date", "type": "date",   "description": "Contract end date (YYYY-MM-DD)",   "required": False},
                {"name": "party_one",        "type": "string", "description": "First party name",                 "required": True},
                {"name": "party_two",        "type": "string", "description": "Second party name",                "required": True},
                {"name": "contract_value",   "type": "number", "description": "Total monetary value",             "required": False},
                {"name": "currency",         "type": "string", "description": "Currency code",                    "required": False},
                {"name": "governing_law",    "type": "string", "description": "Governing jurisdiction",           "required": False},
            ]
        },
        "extraction_prompt": "Extract contract fields including parties, dates, value, and jurisdiction.",
        "validation_rules": [
            {
                "rule": "effective_date < termination_date",
                "fields": ["effective_date", "termination_date"],
                "message": "Effective date must be before termination date",
            }
        ],
    },
    {
        "document_type": "resume",
        "display_name": "Resume / CV",
        "schema_definition": {
            "fields": [
                {"name": "full_name",              "type": "string",   "description": "Candidate full name",      "required": True},
                {"name": "email",                  "type": "string",   "description": "Email address",            "required": True},
                {"name": "phone",                  "type": "string",   "description": "Phone number",             "required": False},
                {"name": "location",               "type": "string",   "description": "City or location",         "required": False},
                {"name": "current_title",          "type": "string",   "description": "Current job title",        "required": False},
                {"name": "current_employer",       "type": "string",   "description": "Current employer",         "required": False},
                {"name": "education_degree",       "type": "string",   "description": "Highest degree obtained",  "required": False},
                {"name": "education_institution",  "type": "string",   "description": "Educational institution",  "required": False},
                {"name": "graduation_year",        "type": "string",   "description": "Year of graduation",       "required": False},
                {"name": "skills",                 "type": "string[]", "description": "List of technical skills",  "required": False},
            ]
        },
        "extraction_prompt": "Extract resume fields including contact info, work experience, education, and skills.",
        "validation_rules": [],
    },
    {
        "document_type": "medical_record",
        "display_name": "Medical Record",
        "schema_definition": {
            "fields": [
                {"name": "patient_name",  "type": "string",   "description": "Patient full name",                  "required": True},
                {"name": "date_of_birth", "type": "date",     "description": "Patient date of birth (YYYY-MM-DD)", "required": False},
                {"name": "mrn",           "type": "string",   "description": "Medical record number",              "required": False},
                {"name": "visit_date",    "type": "date",     "description": "Date of visit (YYYY-MM-DD)",         "required": True},
                {"name": "physician",     "type": "string",   "description": "Attending physician",                "required": False},
                {"name": "diagnosis",     "type": "string",   "description": "Primary diagnosis",                  "required": False},
                {"name": "icd_code",      "type": "string",   "description": "ICD-10 diagnosis code",              "required": False},
                {"name": "medications",   "type": "string[]", "description": "List of prescribed medications",     "required": False},
            ]
        },
        "extraction_prompt": "Extract medical record fields including patient info, visit details, and clinical data.",
        "validation_rules": [],
    },
    {
        "document_type": "receipt",
        "display_name": "Receipt",
        "schema_definition": {
            "fields": [
                {"name": "merchant_name",  "type": "string", "description": "Store or merchant name",  "required": True},
                {"name": "receipt_date",   "type": "date",   "description": "Date of purchase",        "required": True},
                {"name": "total_amount",   "type": "number", "description": "Total amount paid",       "required": True},
                {"name": "tax_amount",     "type": "number", "description": "Tax amount",              "required": False},
                {"name": "payment_method", "type": "string", "description": "Cash, card, etc.",        "required": False},
                {"name": "currency",       "type": "string", "description": "Currency code",           "required": False},
            ]
        },
        "extraction_prompt": "Extract receipt fields including merchant, date, amounts, and payment method.",
        "validation_rules": [],
    },
    {
        "document_type": "other",
        "display_name": "Other / Generic",
        "schema_definition": {
            "fields": [
                {"name": "title",     "type": "string", "description": "Document title",           "required": False},
                {"name": "date",      "type": "date",   "description": "Primary date",             "required": False},
                {"name": "author",    "type": "string", "description": "Author or issuer",         "required": False},
                {"name": "reference", "type": "string", "description": "Reference number",         "required": False},
                {"name": "summary",   "type": "string", "description": "Brief summary of document", "required": False},
            ]
        },
        "extraction_prompt": "Extract key document fields including title, date, author, and summary.",
        "validation_rules": [],
    },
    {
        "document_type": "auto_extract",
        "display_name": "Auto-Detect (extract everything)",
        "schema_definition": {
            "fields": []
        },
        "extraction_prompt": "Automatically detect the document type and extract all relevant fields.",
        "validation_rules": [],
    },
]
