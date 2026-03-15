"""Shared test fixtures for the Document Processor test suite."""

import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture(autouse=True)
def disable_auth():
    """Disable API key auth for all tests by default."""
    mock_settings = MagicMock()
    mock_settings.api_key_enabled = False
    with patch("src.auth.get_settings", return_value=mock_settings):
        yield
