"""Measure end-to-end streaming latency and reliability on every golden question.

Run: python -m evaluation.performance_evaluation
"""

import argparse
import json
import math
import time
from statistics import mean
from uuid import uuid4

from evaluation.common import ARTIFACTS, ROLE, goldens, write_csv
from knowledgehub.observability.callbacks import LOG_PATH, evaluation_trace


FIELDS = ["question_id", "question", "latency_ms", "ttft_ms", "tpot_ms",
          "output_fragments", "input_token_count", "output_token_count",
          "tokens_per_second", "tokens_per_minute", "retry_count", "timeout_count",
          "fallback_count", "error_count", "error_rate", "retry_rate",
          "timeout_rate", "fallback_rate", "success_rate", "abstained", "error_type"]


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * p / 100
    lower, upper = math.floor(position), math.ceil(position)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower), 2)


def trace_events(evaluation_id):
    if not LOG_PATH.exists():
        return []
    with LOG_PATH.open(encoding="utf-8") as file:
        return [event for line in file if (event := json.loads(line)).get("evaluation_id") == evaluation_id]


def run(limit=None, pace_seconds=10):
    from knowledgehub.rag.streaming import answer_question_stream

    rows = []
    report = ARTIFACTS / "performance_evaluation" / "performance_report.csv"
    for case_index, case in enumerate(goldens(limit)):
        if case_index and pace_seconds:
            time.sleep(pace_seconds)
        evaluation_id = str(uuid4())
        row = {"question_id": case["id"], "question": case["question"], "error_type": ""}
        started = time.perf_counter()
        token_times = []
        result = None
        try:
            with evaluation_trace(evaluation_id):
                for event, payload in answer_question_stream(
                    case["question"], top_k=5, role=ROLE, user_id="evaluation-runner",
                ):
                    if event == "token":
                        token_times.append(time.perf_counter())
                    elif event == "result":
                        result = payload
            if result is None:
                raise RuntimeError("Stream did not return a result")
        except Exception as error:
            row["error_type"] = type(error).__name__
        ended = time.perf_counter()
        events = trace_events(evaluation_id)
        llm_ends = [event for event in events if event["event"] == "llm_end"]
        input_count = sum(event.get("input_tokens", 0) for event in llm_ends) if any(
            "input_tokens" in event for event in llm_ends) else None
        output_count = sum(event.get("output_tokens", 0) for event in llm_ends) if any(
            "output_tokens" in event for event in llm_ends) else None
        retries = sum(event["event"] == "retry_scheduled" for event in events)
        timeouts = sum(event["event"] == "call_error" and event.get("error_type") in {
            "TimeoutError", "DeadlineExceeded"} for event in events)
        fallbacks = sum(event["event"] == "fallback_start" for event in events)
        errors = sum(event["event"] in {"call_error", "llm_error", "retriever_error", "node_error"}
                     for event in events)
        latency = ended - started
        unrecovered_model_failure = any(event["event"] == "call_error" and
                                        str(event.get("name", "")).startswith("gemini-chat")
                                        for event in events) and not llm_ends
        success = (
            result is not None and not row["error_type"]
            and not unrecovered_model_failure
            and not (result.get("abstained") and result.get("answer", "").startswith(
                "Answer generation is currently unavailable"))
        )
        row.update(latency_ms=round(latency * 1000, 2),
                   ttft_ms=round((token_times[0] - started) * 1000, 2) if token_times else None,
                   tpot_ms=round((token_times[-1] - token_times[0]) * 1000 / (len(token_times) - 1), 2)
                   if len(token_times) > 1 else None,
                   output_fragments=len(token_times), input_token_count=input_count,
                   output_token_count=output_count,
                   tokens_per_second=round(output_count / latency, 2) if output_count is not None and latency else None,
                   tokens_per_minute=round(output_count * 60 / latency, 2) if output_count is not None and latency else None,
                   retry_count=retries, timeout_count=timeouts, fallback_count=fallbacks,
                   error_count=errors, error_rate=float(not success), retry_rate=float(retries > 0),
                   timeout_rate=float(timeouts > 0), fallback_rate=float(fallbacks > 0),
                   success_rate=float(success), abstained=result.get("abstained") if result else None)
        rows.append(row)
        write_csv(report, rows, FIELDS)
        print(f"{case['id']}: {row['latency_ms']:.0f} ms, success={success}")

    latencies = [row["latency_ms"] for row in rows]
    summary = [{"questions": len(rows), "latency_mean_ms": mean(latencies) if latencies else None,
                "latency_p90_ms": percentile(latencies, 90),
                "latency_p95_ms": percentile(latencies, 95),
                "latency_p99_ms": percentile(latencies, 99),
                **{name: mean(row[name] for row in rows) if rows else None for name in
                   ("error_rate", "retry_rate", "timeout_rate", "fallback_rate", "success_rate")}}]
    write_csv(ARTIFACTS / "performance_evaluation" / "summary.csv", summary, list(summary[0]))
    print(f"Reports: {report.parent}")
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--pace-seconds", type=float, default=10,
                        help="Pause between questions outside the measured request latency")
    args = parser.parse_args()
    run(args.limit, args.pace_seconds)


if __name__ == "__main__":
    main()
