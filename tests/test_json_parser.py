"""Unit tests for the JSONParser utility."""

from src.extraction.json_parser import JSONParser


def test_valid_json():
    result = JSONParser.parse('{"name": "John", "age": 30}')
    assert result == {"name": "John", "age": 30}


def test_json_in_markdown_code_block():
    result = JSONParser.parse('Some text\n```json\n{"status": "ok"}\n```')
    assert result == {"status": "ok"}


def test_malformed_json_repaired_by_json_repair():
    # Missing closing brace — json-repair should handle this
    result = JSONParser.parse('{"field": "value"')
    assert result.get("field") == "value"


def test_completely_invalid_json_returns_empty_dict():
    result = JSONParser.parse("Just a random string with no JSON structure whatsoever.")
    assert result == {}


def test_nested_object():
    result = JSONParser.parse('{"address": {"city": "London", "zip": "EC1A"}}')
    assert result["address"]["city"] == "London"


def test_array_value():
    result = JSONParser.parse('{"skills": ["Python", "Docker", "SQL"]}')
    assert result["skills"] == ["Python", "Docker", "SQL"]