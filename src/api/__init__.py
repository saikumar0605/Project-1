"""
Package exports for the API handlers.
"""

from src.api.documents import router as documents_router
from src.api.extract import router as extract_router

__all__ = ["documents_router", "extract_router"]
