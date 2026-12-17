"""Plain-text document loading."""

import asyncio
import logging
from pathlib import Path

from langchain_core.documents import Document

from responsible_rag.ingest.loaders.base import SourceLoader

logger = logging.getLogger(__name__)


class TextFileLoader(SourceLoader):
    """Loads ``.txt``/``.md``/``.rst`` files verbatim."""

    source_type = "text"
    suffixes = frozenset({".txt", ".md", ".rst", ".markdown"})

    async def load(self, target: str | Path) -> list[Document] | None:
        path = Path(target)
        try:
            text = await asyncio.to_thread(path.read_text, encoding="utf-8", errors="replace")
        except OSError as exc:
            logger.warning("Could not load '%s': %s", path.name, exc)
            return None
        return [Document(page_content=text, metadata={"source": str(path)})]
