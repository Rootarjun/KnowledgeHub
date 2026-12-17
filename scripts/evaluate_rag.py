import json
from pathlib import Path

import pandas as pd
from knowledgehub.rag.service import answer_question
from knowledgehub.retrieval.dense import dense_search
from knowledgehub.retrieval.bm25 import bm25_search
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.retrieval.reranker import hybrid_reranked_search


PROJECT_ROOT = Path(__file__).resolve().parents[1]

GOLDEN_PATH = (
    PROJECT_ROOT / "data" / "evaluation" / "rag_golden_questions.json"
)

REPORT_PATH = PROJECT_ROOT / "data" / "evaluation" / "retrieval_report.csv"


def load_golden_questions():
    with GOLDEN_PATH.open(encoding="utf-8") as file:
        questions = json.load(file)

    required = {"id", "question", "expected_sources", "answer_facts"}

    if not isinstance(questions, list):
        raise ValueError("Golden dataset must be a list")

    for item in questions:
        if not isinstance(item, dict) or not required.issubset(item):
            raise ValueError(f"Invalid golden question: {item}")

    return questions


def recall_at_k(results, expected_sources, k=5):
    if not expected_sources:
        return None

    retrieved = {
        result["metadata"]["document_id"]
        for result in results[:k]
    }

    expected = set(expected_sources)

    return len(retrieved & expected) / len(expected)


def reciprocal_rank(results, expected_sources):
    if not expected_sources:
        return None

    for rank, result in enumerate(results, start=1):
        if result["metadata"]["document_id"] in expected_sources:
            return 1 / rank

    return 0.0


def evaluate_retrieval():
    questions = load_golden_questions()[:5]

    methods = {
        "dense": dense_search,
        "bm25": bm25_search,
        "hybrid": hybrid_search,
        "hybrid_reranked": hybrid_reranked_search,
    }

    records = []

    for item in questions:
        question = item["question"]
        expected_sources = item["expected_sources"]

        print(f"\nEvaluating {item['id']}: {question}")

        for method_name, search_function in methods.items():
            results = search_function(question, top_k=5)

            records.append({
                "question_id": item["id"],
                "method": method_name,
                "recall_at_5": recall_at_k(
                    results,
                    expected_sources,
                ),
                "mrr": reciprocal_rank(
                    results,
                    expected_sources,
                ),
                "retrieved_sources": ", ".join(
                    result["metadata"]["document_id"]
                    for result in results
                ),
            })

    report = pd.DataFrame(records)

    report.to_csv(REPORT_PATH, index=False)

    summary = (
        report.groupby("method")[["recall_at_5", "mrr"]]
        .mean()
        .round(4)
    )

    print("\nRETRIEVAL EVALUATION")
    print(summary)

    print(f"\nReport saved to: {REPORT_PATH}")

    return report
def citation_validity(result):
    citations = result["citations"]

    if not citations:
        return 1.0 if result["abstained"] else 0.0

    retrieved_ids = {
        chunk["chunk_id"]
        for chunk in result["retrieved_chunks"]
    }

    valid = sum(
        citation in retrieved_ids
        for citation in citations
    )

    return valid / len(citations)


def answer_fact_coverage(answer, expected_facts):
    if not expected_facts:
        return None

    answer = answer.lower()

    matched = sum(
        fact.lower() in answer
        for fact in expected_facts
    )

    return matched / len(expected_facts)


def abstention_accuracy(result, expected_sources):
    should_abstain = len(expected_sources) == 0

    return int(result["abstained"] == should_abstain)
def evaluate_answers():
    questions = load_golden_questions()[:5]

    records = []

    for item in questions:
        print(f"\nEvaluating answer: {item['id']}")

        result = answer_question(
            question=item["question"],
            top_k=5,
        )

        records.append({
            "question_id": item["id"],
            "question": item["question"],
            "answer": result["answer"],
            "citations": ", ".join(result["citations"]),
            "citation_validity": citation_validity(result),
            "answer_fact_coverage": answer_fact_coverage(
                result["answer"],
                item["answer_facts"],
            ),
            "abstention_accuracy": abstention_accuracy(
                result,
                item["expected_sources"],
            ),
            "abstained": result["abstained"],
        })

    report = pd.DataFrame(records)

    report_path = (
        PROJECT_ROOT
        / "data"
        / "evaluation"
        / "answer_report.csv"
    )

    report.to_csv(report_path, index=False)

    print("\nANSWER EVALUATION")
    print(
        report[
            [
                "citation_validity",
                "answer_fact_coverage",
                "abstention_accuracy",
            ]
        ].mean().round(4)
    )

    print(f"\nReport saved to: {report_path}")

    return report


def main():
    evaluate_retrieval()
    evaluate_answers()


if __name__ == "__main__":
    main()
