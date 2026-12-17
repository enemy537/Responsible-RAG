"""Tests for relevance-filtered ("up to n") retrieval and prompt grounding."""


from langchain_core.documents import Document

from responsible_rag.config import Settings
from responsible_rag.rag.chain import RAGChain


def make_doc(title: str, content: str, id: str) -> Document:
    return Document(
        id=id,
        page_content=content,
        metadata={"source_id": "s1", "source_title": title, "source_type": "pdf"},
    )


class TestPromptGrounding:
    """Nothing relevant must not be announced to the user."""

    @staticmethod
    def _chain() -> tuple[RAGChain, dict]:
        chain = object.__new__(RAGChain)  # bypass the heavy __init__
        captured: dict = {}

        class StubLLM:
            def complete(self, messages, *, role="answer", **_):
                captured["prompt"] = "\n".join(m["content"] for m in messages)
                return "an answer [1]"

        chain._llm = StubLLM()
        chain._settings = Settings(_env_file=None)
        return chain, captured

    def test_without_documents_it_declines_without_calling_the_model(self):
        chain, captured = self._chain()

        result = chain.answer("What is RAG?", "profile text", "", [])

        assert result.sources == []
        assert "will not answer from general knowledge" in result.answer
        assert captured == {}  # no LLM call

    def test_with_documents_it_grounds_the_answer(self):
        chain, captured = self._chain()
        documents = [make_doc("A paper", "Predictive policing is ...", "a")]

        result = chain.answer("What is predictive policing?", "profile text", "", documents)

        assert "based ONLY on the following context" in captured["prompt"]
        assert "Predictive policing is ..." in captured["prompt"]
        assert len(result.sources) == 1
        assert result.sources[0]["source_title"] == "A paper"

    def test_invoke_retrieves_exactly_once(self):
        chain, _ = self._chain()

        class CountingRetriever:
            def __init__(self) -> None:
                self.calls = 0

            def retrieve_with_stats(self, query: str):
                self.calls += 1
                return [], 0

        chain._retriever = CountingRetriever()

        chain.invoke("question", "profile")

        assert chain._retriever.calls == 1
