from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from knowledgehub.retrieval.bm25 import tokenize
from knowledgehub.retrieval.hybrid import reciprocal_rank_fusion
from knowledgehub.retrieval.reranker import rerank_chunks


def test_tokenization():
    result = tokenize("Motor Insurance Coverage!")

    assert result == ["motor", "insurance", "coverage"]


def test_rrf_ranking():
    dense_results = [
        {"chunk_id": "A", "text": "Policy A", "metadata": {}},
        {"chunk_id": "B", "text": "Policy B", "metadata": {}},
    ]

    bm25_results = [
        {"chunk_id": "B", "text": "Policy B", "metadata": {}},
        {"chunk_id": "C", "text": "Policy C", "metadata": {}},
    ]

    results = reciprocal_rank_fusion(
        [dense_results, bm25_results],
        k=60,
        top_k=3,
    )

    assert len(results) == 3
    assert results[0]["chunk_id"] == "B"
    assert len({item["chunk_id"] for item in results}) == 3


def test_reranking(monkeypatch):
    model = RunnableLambda(lambda _: AIMessage(content='{"score": 8}'))

    monkeypatch.setattr(
        "knowledgehub.retrieval.reranker.get_reranker",
        lambda: model,
    )

    chunks = [
        {"chunk_id": "A", "text": "Insurance coverage", "metadata": {}},
        {"chunk_id": "B", "text": "Claim process", "metadata": {}},
    ]

    results = rerank_chunks(
        "What is insurance coverage?",
        chunks,
        top_k=2,
    )

    assert len(results) == 2
    assert all(0 <= item["rerank_score"] <= 10 for item in results)
