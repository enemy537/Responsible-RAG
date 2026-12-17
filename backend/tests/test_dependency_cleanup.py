"""Lightweight ingestion: PDF reference stripping, text, web and chunker without heavy libraries."""

import asyncio

import pymupdf

from responsible_rag.api.services.source_service import SourceService
from responsible_rag.ingest.chunker import Chunker
from responsible_rag.ingest.loaders import PdfLoader, TextFileLoader
from responsible_rag.ingest.loaders.pdf import strip_references
from responsible_rag.ingest.loaders.web import extract_text


def test_strip_references_matches_plain_and_markdown_headings():
    assert strip_references("Body\n\nReferences\n[1] x") == "Body"
    assert strip_references("Body\n## REFERENCES\n[1] x") == "Body"
    assert strip_references("Body\n7. Bibliography\n[1] x") == "Body"
    assert strip_references("See the references in text.\nMore") == "See the references in text.\nMore"


def test_pdf_loader_extracts_text_without_references(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello responsible AI")
    page = doc.new_page()
    page.insert_text((72, 72), "References")
    page.insert_text((72, 100), "Smith 2020")
    path = tmp_path / "a.pdf"
    doc.save(path)
    docs = asyncio.run(PdfLoader().load(path))
    assert docs[0].page_content == "Hello responsible AI"


def test_text_loader_replaces_invalid_bytes(tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes(b"ok \xff end")
    docs = asyncio.run(TextFileLoader().load(path))
    assert docs[0].page_content == "ok � end"
    assert docs[0].metadata["source"] == str(path)


def test_extract_text_drops_scripts_and_navigation():
    html = "<html><nav>menu</nav><script>x()</script><body><p>Hi</p><footer>f</footer></body></html>"
    assert extract_text(html) == "Hi"


def test_chunker_splits_long_text():
    from langchain_core.documents import Document

    chunks = Chunker(100, 10).chunk([Document(page_content="word " * 200, metadata={"a": 1})])
    assert len(chunks) > 5 and all(len(c.page_content) <= 100 for c in chunks)
    assert chunks[0].metadata == {"a": 1}


class _Catalog:
    def __init__(self, row):
        self.row, self.deleted = row, []

    def get(self, sid):
        return self.row

    def delete(self, sid):
        self.deleted.append(sid)
        return True


class _Vectors:
    def __init__(self):
        self.calls = []

    def delete_by_source(self, index, source_id):
        self.calls.append((index, source_id))


def test_delete_source_removes_vectors_then_catalogue_row():
    vectors = _Vectors()
    catalog = _Catalog({"source_id": "s1", "kb": "profiles"})
    assert SourceService(catalog=catalog, vectors=vectors).delete_source("s1") is True
    assert vectors.calls == [("profiles", "s1")] and catalog.deleted == ["s1"]


def test_delete_unknown_source_is_false():
    vectors = _Vectors()
    assert SourceService(catalog=_Catalog(None), vectors=vectors).delete_source("x") is False
    assert vectors.calls == []
