"""PDF loading with reference-section trimming."""

import asyncio
import logging
import re
from pathlib import Path

import pymupdf
from langchain_core.documents import Document

from responsible_rag.ingest.loaders.base import SourceLoader

logger = logging.getLogger(__name__)

# Academic reference/bibliography headings, dropped before embedding. Plain
# text has no markdown markers, so the heading is a line of its own.
_REFERENCE_HEADING = re.compile(
    r"^(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:References|Bibliography|Works\s+Cited"
    r"|References\s+and\s+Notes|Cited\s+References"
    r"|References\s+and\s+Further\s+Reading|Reference\s+List)\s*:?$",
    re.IGNORECASE,
)


def strip_references(text: str) -> str:
    """Cut everything from the first reference heading onward."""
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if _REFERENCE_HEADING.match(line.strip()):
            return "\n".join(lines[:index]).strip()
    return text.strip()


def _extract_text(path: Path) -> str | None:
    """Extract the text of a PDF without its references, or ``None`` on failure."""
    try:
        document = pymupdf.open(str(path))
    except Exception as exc:
        logger.warning("Could not open PDF '%s': %s", path.name, exc)
        return None

    try:
        text = "\n\n".join(page.get_text("text") for page in document)
    except Exception as exc:
        logger.warning("Could not extract text from PDF '%s': %s", path.name, exc)
        return None
    finally:
        document.close()

    cleaned = strip_references(text)
    # Drop lone surrogates that PDF text extraction can leave behind.
    return cleaned.encode("utf-8", errors="surrogatepass").decode("utf-8", errors="ignore")


class PdfLoader(SourceLoader):
    """Extracts the text of a PDF, without its reference section."""

    source_type = "pdf"
    suffixes = frozenset({".pdf"})

    async def load(self, target: str | Path) -> list[Document] | None:
        path = Path(target)
        text = await asyncio.to_thread(_extract_text, path)
        if not text:
            return None
        return [Document(page_content=text, metadata={"source": str(path), "type": "pdf"})]
