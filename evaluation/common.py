"""Shared dataset, retrieval and report helpers."""

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "data" / "evaluation" / "rag_golden_questions.json"
ARTIFACTS = ROOT / "artifacts"
ROLE = "claims_reviewer"  # Includes reviewer-only historical examples.


def goldens(limit=None):
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate golden question ID")
    return cases[:limit] if limit is not None else cases


def write_csv(path: Path, rows: list[dict], fields: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({key: f"{value:.2f}" if isinstance(value, float) else value
                          for key, value in row.items()} for row in rows)


def search_methods():
    from knowledgehub.retrieval.bm25 import bm25_search
    from knowledgehub.retrieval.dense import dense_search
    from knowledgehub.retrieval.hybrid import hybrid_search
    from knowledgehub.retrieval.reranker import rerank_chunks

    return {
        "dense": lambda q, k: dense_search(q, top_k=k, role=ROLE),
        "bm25": lambda q, k: bm25_search(q, top_k=k, role=ROLE),
        "hybrid": lambda q, k: hybrid_search(q, top_k=k, role=ROLE),
        "hybrid_reranked": lambda q, k: rerank_chunks(
            q, hybrid_search(q, top_k=max(8, k), role=ROLE), top_k=k,
        ),
    }


def source_ids(chunks):
    """One rank per document, preserving first occurrence among chunks."""
    return list(dict.fromkeys(chunk["metadata"]["document_id"] for chunk in chunks))


def generate_from_chunks(question, chunks):
    """Run the production RAG prompt against a chosen retriever's chunks."""
    from langchain_core.output_parsers import PydanticOutputParser
    from knowledgehub.prompts.rag_answer import RAG_PROMPT
    from knowledgehub.rag.service import RAGAnswer, format_context, get_llm, supported_citations

    fallback = {"answer": "Insufficient evidence to answer this question.",
                "citations": [], "abstained": True, "retrieved_chunks": chunks}
    if not chunks:
        return fallback
    parser = PydanticOutputParser(pydantic_object=RAGAnswer)
    response = (RAG_PROMPT | get_llm() | parser).invoke({
        "question": question,
        "context": format_context(chunks),
        "format_instructions": parser.get_format_instructions(),
    })
    citations = supported_citations(question, response, chunks)
    if response.abstained or not citations:
        return fallback
    return {"answer": response.answer, "citations": list(citations),
            "abstained": False, "retrieved_chunks": chunks}
