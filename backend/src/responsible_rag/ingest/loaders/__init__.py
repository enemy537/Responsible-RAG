"""Source loaders and the registry that resolves them."""

from responsible_rag.ingest.loaders.base import SourceLoader
from responsible_rag.ingest.loaders.pdf import PdfLoader
from responsible_rag.ingest.loaders.registry import (
    DEFAULT_SIZE_LIMIT,
    MEDIA_SUFFIXES,
    SIZE_LIMITS,
    LoaderRegistry,
)
from responsible_rag.ingest.loaders.text import TextFileLoader
from responsible_rag.ingest.loaders.web import WebPageLoader

__all__ = [
    "DEFAULT_SIZE_LIMIT",
    "MEDIA_SUFFIXES",
    "LoaderRegistry",
    "PdfLoader",
    "SIZE_LIMITS",
    "SourceLoader",
    "TextFileLoader",
    "WebPageLoader",
]
