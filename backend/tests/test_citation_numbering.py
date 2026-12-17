"""[n] in an answer is the nth retrieved chunk; citations must keep that number."""

from langchain_core.documents import Document

from responsible_rag.api.mappers.chat import build_citations
from responsible_rag.rag.chain import _clean_excerpt, _extract_source_metadata


def _doc(source_id: str, text: str) -> Document:
    return Document(
        page_content=text, metadata={"source_id": source_id, "source_title": source_id.upper()}
    )


def test_chunks_of_one_source_keep_their_own_numbers():
    sources = _extract_source_metadata([_doc("a", "one"), _doc("a", "two"), _doc("b", "three")])

    assert [(s["number"], s["source_id"]) for s in sources] == [(1, "a"), (2, "a"), (3, "b")]


def test_only_cited_chunks_become_citations_with_their_chunk_number():
    sources = _extract_source_metadata([_doc(x, x) for x in "abcdef"])

    citations = build_citations(sources, frozenset({1, 4, 6}))

    assert [(c.number, c.source_id) for c in citations] == [(1, "a"), (4, "d"), (6, "f")]


def test_an_answer_that_cites_nothing_has_no_citations():
    assert build_citations(_extract_source_metadata([_doc("a", "x")]), frozenset()) == []


def test_excerpts_drop_table_markup():
    assert (
        _clean_excerpt("|Lu et al. (2018)|X<br>X<br/>X|\n\n  next") == "Lu et al. (2018) X X X next"
    )


def test_excerpts_drop_markdown_and_page_markers():
    raw = "**Marina L. Gavrilova** ## Intro --- end of page.page_number=6 --- text"
    assert _clean_excerpt(raw) == "Marina L. Gavrilova Intro text"
