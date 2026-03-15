-- ============================================================
-- SEED EXTRACTION SCHEMAS
-- Run after init_db.sql
-- ============================================================

-- Contract Schema
INSERT INTO extraction_schemas (id, document_type, display_name, schema_definition, extraction_prompt, validation_rules)
VALUES ('e458e2a1-12c8-47d3-bd3a-79a836d5fc11', 'contract', 'Contract / Agreement', '{
    "fields": [
        {"name": "parties", "type": "string[]", "required": true, "description": "All parties to the contract"},
        {"name": "effective_date", "type": "date", "required": true, "description": "When contract takes effect"},
        {"name": "termination_date", "type": "date", "required": false, "description": "When contract expires"},
        {"name": "payment_terms", "type": "string", "required": false, "description": "e.g., Net 30, Net 60"},
        {"name": "governing_law", "type": "string", "required": false, "description": "Jurisdiction / governing law"},
        {"name": "total_value", "type": "number", "required": false, "description": "Total contract value in USD"},
        {"name": "auto_renewal", "type": "boolean", "required": false, "description": "Does contract auto-renew?"},
        {"name": "notice_period_days", "type": "number", "required": false, "description": "Days of notice for termination"},
        {"name": "confidentiality_clause", "type": "boolean", "required": false, "description": "Has confidentiality/NDA clause"},
        {"name": "non_compete_clause", "type": "boolean", "required": false, "description": "Has non-compete clause"},
        {"name": "intellectual_property", "type": "string", "required": false, "description": "IP ownership terms"},
        {"name": "termination_conditions", "type": "string", "required": false, "description": "Conditions for early termination"}
    ]
}',
'You are a contract analysis expert. Extract all specified fields from the contract document below.

EXTRACTION SCHEMA:
{
    "parties": {"type": "string[]", "required": true, "description": "All parties to the contract"},
    "effective_date": {"type": "date", "required": true, "format": "YYYY-MM-DD"},
    "termination_date": {"type": "date", "required": false},
    "total_value": {"type": "number", "required": false, "description": "Total contract value in USD"},
    "payment_terms": {"type": "string", "required": false},
    "governing_law": {"type": "string", "required": false},
    "auto_renewal": {"type": "boolean", "required": false},
    "notice_period_days": {"type": "number", "required": false},
    "confidentiality_clause": {"type": "boolean", "required": false},
    "non_compete_clause": {"type": "boolean", "required": false},
    "intellectual_property": {"type": "string", "required": false},
    "termination_conditions": {"type": "string", "required": false}
}

RULES:
1. Return valid JSON only, no explanations.
2. For each field, include "value" and "confidence" (0-1).
3. If a field is not found, set value to null, confidence 0.
4. For dates, use YYYY-MM-DD format.
5. For monetary values, return numbers without currency symbols.
6. Include "source_text" with the exact excerpt where you found each value (max 100 chars).',
'[{"rule": "effective_date < termination_date", "fields": ["effective_date", "termination_date"], "message": "Effective date must be before termination date"}]'
)
ON CONFLICT (document_type) DO NOTHING;


-- Invoice Schema
INSERT INTO extraction_schemas (id, document_type, display_name, schema_definition, extraction_prompt, validation_rules)
VALUES ('f9b876a4-8b65-4f32-ab33-156c78a3b5c2', 'invoice', 'Invoice', '{
    "fields": [
        {"name": "vendor_name", "type": "string", "required": true, "description": "Name of the vendor/supplier"},
        {"name": "vendor_address", "type": "string", "required": false, "description": "Vendor address"},
        {"name": "invoice_number", "type": "string", "required": true, "description": "Invoice number/ID"},
        {"name": "invoice_date", "type": "date", "required": true, "description": "Date of invoice"},
        {"name": "due_date", "type": "date", "required": false, "description": "Payment due date"},
        {"name": "line_items", "type": "object[]", "required": true, "description": "Array of {description, quantity, unit_price, amount}"},
        {"name": "subtotal", "type": "number", "required": true, "description": "Subtotal before tax"},
        {"name": "tax_rate", "type": "number", "required": false, "description": "Tax rate percentage"},
        {"name": "tax_amount", "type": "number", "required": false, "description": "Total tax amount"},
        {"name": "total", "type": "number", "required": true, "description": "Grand total"},
        {"name": "payment_terms", "type": "string", "required": false, "description": "Payment terms"},
        {"name": "purchase_order", "type": "string", "required": false, "description": "PO number if referenced"}
    ]
}',
'You are an invoice processing expert. Extract all specified fields from this invoice.

EXTRACTION SCHEMA:
{
    "vendor_name": {"type": "string", "required": true},
    "vendor_address": {"type": "string", "required": false},
    "invoice_number": {"type": "string", "required": true},
    "invoice_date": {"type": "date", "required": true, "format": "YYYY-MM-DD"},
    "due_date": {"type": "date", "required": false},
    "line_items": {"type": "object[]", "required": true, "description": "Array of {description, quantity, unit_price, amount}"},
    "subtotal": {"type": "number", "required": true},
    "tax_rate": {"type": "number", "required": false},
    "tax_amount": {"type": "number", "required": false},
    "total": {"type": "number", "required": true},
    "payment_terms": {"type": "string", "required": false},
    "purchase_order": {"type": "string", "required": false}
}

RULES:
1. Return valid JSON only, no explanations.
2. For each field, include "value" and "confidence" (0-1).
3. If a field is not found, set value to null, confidence 0.
4. For dates, use YYYY-MM-DD format.
5. For monetary values, return numbers without currency symbols.
6. Include "source_text" with the exact excerpt where you found each value (max 100 chars).',
'[{"rule": "subtotal + tax_amount ≈ total", "fields": ["subtotal", "tax_amount", "total"], "message": "Subtotal + tax should equal total"}, {"rule": "invoice_date <= due_date", "fields": ["invoice_date", "due_date"], "message": "Invoice date should be before or equal to due date"}]'
)
ON CONFLICT (document_type) DO NOTHING;


-- Resume Schema
INSERT INTO extraction_schemas (id, document_type, display_name, schema_definition, extraction_prompt, validation_rules)
VALUES ('1df9b422-9a3b-48c2-bb5c-89736c4b9d10', 'resume', 'Resume / CV', '{
    "fields": [
        {"name": "name", "type": "string", "required": true, "description": "Full name of the candidate"},
        {"name": "email", "type": "string", "required": true, "description": "Email address"},
        {"name": "phone", "type": "string", "required": false, "description": "Phone number"},
        {"name": "location", "type": "string", "required": false, "description": "City/State/Country"},
        {"name": "summary", "type": "string", "required": false, "description": "Professional summary or objective"},
        {"name": "education", "type": "object[]", "required": false, "description": "Array of {degree, institution, year, gpa}"},
        {"name": "experience", "type": "object[]", "required": false, "description": "Array of {title, company, start_date, end_date, description}"},
        {"name": "skills", "type": "string[]", "required": false, "description": "List of technical and soft skills"},
        {"name": "certifications", "type": "string[]", "required": false, "description": "Professional certifications"},
        {"name": "languages", "type": "string[]", "required": false, "description": "Languages spoken"}
    ]
}',
'You are a resume/CV parsing expert. Extract all specified fields from this resume.

EXTRACTION SCHEMA:
{
    "name": {"type": "string", "required": true},
    "email": {"type": "string", "required": true},
    "phone": {"type": "string", "required": false},
    "location": {"type": "string", "required": false},
    "summary": {"type": "string", "required": false},
    "education": {"type": "object[]", "required": false, "description": "Array of {degree, institution, year, gpa}"},
    "experience": {"type": "object[]", "required": false, "description": "Array of {title, company, start_date, end_date, description}"},
    "skills": {"type": "string[]", "required": false},
    "certifications": {"type": "string[]", "required": false},
    "languages": {"type": "string[]", "required": false}
}

RULES:
1. Return valid JSON only, no explanations.
2. For each field, include "value" and "confidence" (0-1).
3. If a field is not found, set value to null, confidence 0.
4. For dates, use YYYY-MM-DD format where applicable.
5. Include "source_text" with the exact excerpt where you found each value (max 100 chars).',
'[]'
)
ON CONFLICT (document_type) DO NOTHING;


-- Receipt Schema
INSERT INTO extraction_schemas (id, document_type, display_name, schema_definition, extraction_prompt, validation_rules)
VALUES ('8a1b945d-4f1c-4389-9b98-35682c7f1a30', 'receipt', 'Receipt', '{
    "fields": [
        {"name": "merchant_name", "type": "string", "required": true, "description": "Name of the merchant/store"},
        {"name": "merchant_address", "type": "string", "required": false, "description": "Store address"},
        {"name": "receipt_date", "type": "date", "required": true, "description": "Date of purchase"},
        {"name": "items", "type": "object[]", "required": true, "description": "Array of {description, quantity, price}"},
        {"name": "subtotal", "type": "number", "required": false, "description": "Subtotal before tax"},
        {"name": "tax", "type": "number", "required": false, "description": "Tax amount"},
        {"name": "total", "type": "number", "required": true, "description": "Total amount paid"},
        {"name": "payment_method", "type": "string", "required": false, "description": "Cash, Credit Card, etc."},
        {"name": "receipt_number", "type": "string", "required": false, "description": "Receipt/transaction number"}
    ]
}',
'You are a receipt parsing expert. Extract all specified fields from this receipt.

RULES:
1. Return valid JSON only, no explanations.
2. For each field, include "value" and "confidence" (0-1).
3. If a field is not found, set value to null, confidence 0.
4. For dates, use YYYY-MM-DD format.
5. For monetary values, return numbers without currency symbols.
6. Include "source_text" with the exact excerpt where you found each value (max 100 chars).',
'[{"rule": "subtotal + tax ≈ total", "fields": ["subtotal", "tax", "total"], "message": "Subtotal + tax should equal total"}]'
)
ON CONFLICT (document_type) DO NOTHING;


-- Other / Generic Schema
INSERT INTO extraction_schemas (id, document_type, display_name, schema_definition, extraction_prompt, validation_rules)
VALUES ('5b3c8f1e-9a00-4122-8b3d-9d46f5c83a12', 'other', 'Other / Generic', '{
    "fields": [
        {"name": "title", "type": "string", "required": false, "description": "Document title"},
        {"name": "date", "type": "date", "required": false, "description": "Primary date on the document"},
        {"name": "author", "type": "string", "required": false, "description": "Author or creator"},
        {"name": "summary", "type": "string", "required": false, "description": "Brief summary of the document content"},
        {"name": "key_entities", "type": "string[]", "required": false, "description": "People, organizations, or places mentioned"},
        {"name": "key_dates", "type": "object[]", "required": false, "description": "Array of {date, context}"},
        {"name": "key_amounts", "type": "object[]", "required": false, "description": "Array of {amount, context}"}
    ]
}',
'You are a document analysis expert. Extract key structured fields from this document.

RULES:
1. Return valid JSON only, no explanations.
2. For each field, include "value" and "confidence" (0-1).
3. If a field is not found, set value to null, confidence 0.
4. For dates, use YYYY-MM-DD format.
5. Include "source_text" with the exact excerpt where you found each value (max 100 chars).',
'[]'
)
ON CONFLICT (document_type) DO NOTHING;
