"""Kept so that `from chakudya.errors import ChakudyaApiError` still works."""

from .client import ChakudyaApiError

__all__ = ["ChakudyaApiError"]
