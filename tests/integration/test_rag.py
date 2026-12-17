from knowledgehub.rag.service import answer_question, format_context


def test_context_formatting():
    chunks = [
        {
            "chunk_id": "POL-001-chunk-0",
            "text": "Motor insurance covers accidental damage.",
            "metadata": {
                "document_id": "POL-001",
                "source_type": "policy",
                "page": 1,
            },
        }
    ]

    context = format_context(chunks)

    assert "POL-001-chunk-0" in context
    assert "POL-001" in context
    assert "Motor insurance covers accidental damage." in context


def test_abstention_without_evidence(monkeypatch):
    monkeypatch.setattr(
        "knowledgehub.rag.service.hybrid_reranked_search",
        lambda **kwargs: [],
    )

    result = answer_question("Unknown policy question")

    assert result["abstained"] is True
    assert result["citations"] == []
    assert result["retrieved_chunks"] == []