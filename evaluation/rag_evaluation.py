"""Rank retrieval algorithms on every golden question.

Run: python -m evaluation.rag_evaluation --k 5
"""

import argparse
import math
import time
from statistics import mean

from evaluation.common import ARTIFACTS, generate_from_chunks, goldens, search_methods, source_ids, write_csv


FIELDS = ["question_id", "question", "algorithm", "k", "retrieved_sources",
          "precision_at_k", "recall_at_k", "f1_at_k", "hit_rate_at_k",
          "ap_at_k", "mrr", "ndcg_at_k", "citation_accuracy",
          "abstention_accuracy", "combined_score", "abstained", "error_type"]
SCORE_FIELDS = FIELDS[5:14]


def retrieval_scores(ranked, case, k):
    expected = set(case["expected_sources"])
    if not expected:
        return {key: None for key in SCORE_FIELDS[:7]}
    ranked = ranked[:k]
    hits = [source in expected for source in ranked]
    matched = sum(hits)
    precision = matched / k
    recall = matched / len(expected)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    ap = sum(sum(hits[:rank]) / rank for rank, hit in enumerate(hits, 1) if hit) / len(expected)
    mrr = next((1 / rank for rank, hit in enumerate(hits, 1) if hit), 0.0)
    grades = case.get("relevance_grades") or {source: 1 for source in expected}
    dcg = sum((2 ** grades.get(source, 0) - 1) / math.log2(rank + 1)
              for rank, source in enumerate(ranked, 1))
    ideal = sum((2 ** grade - 1) / math.log2(rank + 1)
                for rank, grade in enumerate(sorted(grades.values(), reverse=True)[:k], 1))
    return dict(zip(SCORE_FIELDS[:7],
                    (precision, recall, f1, float(bool(matched)), ap, mrr, dcg / ideal if ideal else 0.0)))


def citation_accuracy(citations, chunks, expected_sources, abstained, should_abstain):
    if not citations:
        return None if abstained and should_abstain else 0.0
    by_chunk = {chunk["chunk_id"]: chunk["metadata"]["document_id"] for chunk in chunks}
    return sum(by_chunk.get(citation) in expected_sources for citation in citations) / len(citations)


def combined_score(row):
    available = [row[field] for field in SCORE_FIELDS if row[field] is not None]
    return round(mean(available), 2) if available else None


def run(k=5, limit=None, skip_generation=False, pace_seconds=25):
    if k < 1:
        raise ValueError("k must be positive")
    rows = []
    methods = search_methods()
    report = ARTIFACTS / "rag_evaluation" / "retrieval_report.csv"
    for case_index, case in enumerate(goldens(limit)):
        if case_index and pace_seconds:
            time.sleep(pace_seconds)
        for algorithm, search in methods.items():
            row = {"question_id": case["id"], "question": case["question"],
                   "algorithm": algorithm, "k": k, "error_type": "", "abstained": None}
            row.update({field: None for field in SCORE_FIELDS})
            try:
                chunks = search(case["question"], k)
                row["retrieved_sources"] = ";".join(source_ids(chunks))
                row.update(retrieval_scores(source_ids(chunks), case, k))
                if skip_generation:
                    row.update(citation_accuracy=None, abstention_accuracy=None)
                    row["combined_score"] = combined_score(row)
                else:
                    try:
                        result = generate_from_chunks(case["question"], chunks)
                        row["abstained"] = result["abstained"]
                        row["citation_accuracy"] = citation_accuracy(
                            result["citations"], chunks, set(case["expected_sources"]),
                            result["abstained"], case["should_abstain"],
                        )
                        row["abstention_accuracy"] = float(result["abstained"] == case["should_abstain"])
                        row["combined_score"] = combined_score(row)
                    except Exception as error:
                        row["error_type"] = f"generation:{type(error).__name__}"
                        row["combined_score"] = None
            except Exception as error:
                row["error_type"] = f"retrieval:{type(error).__name__}"
                row["combined_score"] = None
            rows.append(row)
            write_csv(report, rows, FIELDS)
            print(f"{case['id']} {algorithm}: {row['error_type'] or 'scored'}", flush=True)

    summary = []
    for algorithm in methods:
        selected = [row for row in rows if row["algorithm"] == algorithm]
        answerable_ap = [row["ap_at_k"] for row in selected if row["ap_at_k"] is not None]
        completed = [row["combined_score"] for row in selected if row["combined_score"] is not None]
        summary.append({"algorithm": algorithm, "questions": len(selected),
                        "scored_questions": len(completed),
                        "mean_combined_score": mean(completed) if completed else None,
                        "map_at_k": mean(answerable_ap) if answerable_ap else None,
                        "errors": sum(bool(row["error_type"]) for row in selected)})
    summary.sort(key=lambda row: (row["scored_questions"] != row["questions"],
                                  -(row["mean_combined_score"] or 0), row["algorithm"]))
    write_csv(ARTIFACTS / "rag_evaluation" / "algorithm_summary.csv", summary,
              ["algorithm", "questions", "scored_questions", "mean_combined_score", "map_at_k", "errors"])
    for rank, item in enumerate(summary, 1):
        score = f"{item['mean_combined_score']:.4f}" if item["mean_combined_score"] is not None else "N/A"
        print(f"{rank}. {item['algorithm']}: {score} ({item['scored_questions']}/{item['questions']} scored)")
    if summary and summary[0]["scored_questions"] == summary[0]["questions"]:
        print(f"Best algorithm: {summary[0]['algorithm']}")
    else:
        print("Best algorithm: unavailable until all questions are scored")
    print(f"Reports: {report.parent}")
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--skip-generation", action="store_true",
                        help="Score retrieval only; leave citation and abstention blank")
    parser.add_argument("--pace-seconds", type=float, default=25,
                        help="Pause between questions to respect provider rate limits")
    args = parser.parse_args()
    run(args.k, args.limit, args.skip_generation, args.pace_seconds)


if __name__ == "__main__":
    main()
