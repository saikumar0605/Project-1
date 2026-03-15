"""Unit tests for the Field Validator (Phase 3)."""

import pytest
from src.extraction.validator import FieldValidator
from src.models.database import ExtractionSchema

@pytest.fixture
def invoice_schema():
    schema = ExtractionSchema(
        document_type="invoice",
        display_name="Invoice",
        schema_definition={
            "fields": [
                {"name": "vendor_name", "type": "string", "required": True},
                {"name": "date", "type": "date", "required": True},
                {"name": "subtotal", "type": "number"},
                {"name": "tax", "type": "number"},
                {"name": "total", "type": "number", "required": True}
            ]
        },
        validation_rules=[
            {"rule": "subtotal + tax ≈ total", "fields": ["subtotal", "tax", "total"], "message": "Totals do not add up"}
        ]
    )
    return schema

@pytest.fixture
def validator():
    return FieldValidator()

# ------ P3-T11, P3-T12, P3-T15: Type checking & requirements ------
def test_basic_validation_passes(validator, invoice_schema):
    data = {
        "vendor_name": "Acme Corp",
        "date": "2026-03-11",
        "subtotal": 100.0,
        "tax": 5.0,
        "total": 105.0
    }
    
    passed, errors = validator.validate(data, invoice_schema)
    assert passed is True
    assert len(errors) == 0

def test_missing_required_field(validator, invoice_schema):
    data = {"date": "2026-03-11", "total": 100.0} # Missing required vendor_name
    
    passed, errors = validator.validate(data, invoice_schema)
    assert passed is False
    assert any("vendor_name" in err["message"] for err in errors)

def test_invalid_types(validator, invoice_schema):
    data = {
        "vendor_name": "Acme Corp",
        "date": "March 11th", # Invalid date type natively
        "subtotal": "abc",    # Invalid number
        "total": 105.0
    }
    
    passed, errors = validator.validate(data, invoice_schema)
    assert passed is False
    assert any("subtotal" in err["fields"] for err in errors)
    
# ------ P3-T14: Cross-field rules (Invoice totals) ------
def test_cross_field_math_rule_pass(validator, invoice_schema):
    data = {
        "vendor_name": "Acme", "date": "2026-03-11",
        "subtotal": 100.0, "tax": 10.0, "total": 110.0
    }
    passed, errors = validator.validate(data, invoice_schema)
    assert passed is True

def test_cross_field_math_rule_fail(validator, invoice_schema):
    data = {
        "vendor_name": "Acme", "date": "2026-03-11",
        "subtotal": 100.0, "tax": 10.0, "total": 500.0 # Math fails
    }
    passed, errors = validator.validate(data, invoice_schema)
    assert passed is False
    assert any("Totals do not add up" in err["message"] for err in errors)

# ------ P3-T13: Cross-field dates ------
def test_cross_field_date_rule(validator):
    contract_schema = ExtractionSchema(
        schema_definition={
            "fields": [
                {"name": "start_date", "type": "date"},
                {"name": "end_date", "type": "date"}
            ]
        },
        validation_rules=[
            {"rule": "start_date < end_date", "fields": ["start_date", "end_date"], "message": "Date rule failed"}
        ]
    )
    
    # Valid
    passed, errors = validator.validate({"start_date": "2026-01-01", "end_date": "2026-12-31"}, contract_schema)
    assert passed is True
    
    # Invalid
    passed, errors = validator.validate({"start_date": "2026-12-31", "end_date": "2026-01-01"}, contract_schema)
    assert passed is False
    assert "Date rule failed" in errors[0]["message"]
