"""Document chunker: recursive character splitting on paragraph, line and word boundaries."""

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


class Chunker:
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200) -> None:
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap, separators=_SEPARATORS
        )

    def chunk(self, docs: list[Document]) -> list[Document]:
        return self._splitter.split_documents(docs)
