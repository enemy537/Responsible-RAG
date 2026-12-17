"""Webpage scraping loader."""

import logging

import httpx
from bs4 import BeautifulSoup
from langchain_core.documents import Document

from responsible_rag.ingest.loaders.base import SourceLoader

logger = logging.getLogger(__name__)

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
_NOISE_TAGS = ("script", "style", "nav", "footer")


def extract_text(html: str) -> str:
    """Visible text of an HTML page, without scripts, styles, navigation and footers."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()
    return soup.get_text("\n", strip=True)


class WebPageLoader(SourceLoader):
    """Scrapes a webpage into a document."""

    source_type = "webpage"

    async def load(self, target: str) -> list[Document] | None:
        url = str(target)
        try:
            async with httpx.AsyncClient(
                headers=_BROWSER_HEADERS, timeout=30, follow_redirects=True
            ) as client:
                response = await client.get(url)
            text = extract_text(response.text)
        except Exception as exc:
            logger.warning("Failed to scrape webpage '%s': %s", url, exc)
            return None
        if not text:
            return None
        return [Document(page_content=text, metadata={"source": url, "type": "webpage"})]
