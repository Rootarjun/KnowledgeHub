"""Aggregate recent component logs into a disposable dashboard snapshot."""

import argparse
import json
import math
import os
import re
import threading
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
SNAPSHOT = Path(__file__).resolve().parent / "tmp" / "metrics.json"
LINE = re.compile(r"^(\S+) (\w+) (\S+) (.*)$")
FIELD = re.compile(r"(?:^| )([a-z_]+)=([^ ]+)")
AGENTS = ("agent_policy", "agent_evidence", "agent_coordinator", "agent_tool")


def read_events(component, since, max_lines=50000):
    path = LOG_DIR / f"{component}.log"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        recent = deque(handle, maxlen=max_lines)
    events = []
    for line in recent:
        match = LINE.match(line.strip())
        if not match:
            continue
        try:
            stamp = datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            continue
        if stamp < since:
            continue
        fields = dict(FIELD.findall(match.group(4)))
        events.append({"time": stamp, "level": match.group(2), **fields})
    return events


def number(event, key):
    try:
        return float(event.get(key, 0))
    except (ValueError, TypeError):
        return 0.0


def percentile(values, rank):
    if not values:
        return 0.0
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, math.ceil(rank * len(ordered)) - 1)], 2)


def collect(hours=24):
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)
    data = {name: read_events(name, since) for name in
            ("backend", "llm", "rag", "router", "guardrails", "tools", "errors",
             "callbacks", *AGENTS)}

    requests = [event for event in data["backend"] if
                (event.get("event") == "stream_end" or
                 (event.get("event") == "request_end" and
                  not event.get("route", "").endswith("/stream")))]
    request_errors = sum(event.get("status") == "error" or number(event, "status_code") >= 500
                         for event in requests)
    request_durations = [number(event, "duration_ms") for event in requests]
    buckets = defaultdict(lambda: {"requests": 0, "errors": 0})
    for event in requests:
        utc_time = event["time"].astimezone(timezone.utc)
        stamp = utc_time.replace(minute=(utc_time.minute // 5) * 5,
                                 second=0, microsecond=0)
        key = stamp.isoformat()
        buckets[key]["requests"] += 1
        buckets[key]["errors"] += int(event.get("status") == "error" or
                                      number(event, "status_code") >= 500)

    llm_ends = [event for event in data["llm"] if event.get("event") == "llm_end"]
    llm_errors = [event for event in data["llm"] if event.get("event") == "llm_error"]
    reliability_events = [event for component in ("llm", "rag", "tools", "router", "callbacks")
                          for event in data[component]]
    rag_answers = [event for event in data["rag"] if event.get("event") == "answer_end"]
    retrievals = [event for event in data["rag"] if event.get("event") == "retriever_end"]
    router = data["router"]
    guardrails = data["guardrails"]
    tools = [event for event in data["tools"] if event.get("event") == "tool_call"]
    agent_rows = []
    for name in AGENTS:
        events = data[name]
        ended = [event for event in events if event.get("event") == "end"]
        agent_rows.append({
            "agent": name.removeprefix("agent_").replace("_", " ").title(),
            "completed": len(ended),
            "errors": sum(event.get("event") == "error" for event in events),
            "p95_ms": percentile([number(event, "duration_ms") for event in ended], 0.95),
        })

    return {
        "generated_at": now.isoformat(), "window_hours": hours,
        "api": {
            "requests": len(requests), "errors": request_errors,
            "error_rate_pct": round(100 * request_errors / len(requests), 2) if requests else 0,
            "p50_ms": percentile(request_durations, 0.50),
            "p95_ms": percentile(request_durations, 0.95),
            "p90_ms": percentile(request_durations, 0.90),
            "p99_ms": percentile(request_durations, 0.99),
            "timeline": [{"time": key, **value} for key, value in sorted(buckets.items())],
        },
        "llm": {
            "completed": len(llm_ends), "errors": len(llm_errors),
            "input_tokens": int(sum(number(event, "input_tokens") for event in llm_ends)),
            "output_tokens": int(sum(number(event, "output_tokens") for event in llm_ends)),
            "p95_ms": percentile([number(event, "duration_ms") for event in llm_ends], 0.95),
            "ttft_p95_ms": percentile([number(event, "ttft_ms") for event in llm_ends
                                       if event.get("ttft_ms")], 0.95),
            "success_rate_pct": round(100 * len(llm_ends) / (len(llm_ends) + len(llm_errors)), 2)
            if llm_ends or llm_errors else 0,
            "output_tokens_per_second": round(sum(
                number(event, "output_tokens") / (number(event, "duration_ms") / 1000)
                for event in llm_ends if number(event, "duration_ms") > 0
            ) / len(llm_ends), 2) if llm_ends else 0,
        },
        "rag": {
            "answers": len(rag_answers),
            "abstentions": sum(event.get("abstained") == "True" for event in rag_answers),
            "retrievals": len(retrievals),
            "retrieval_hit_rate_pct": round(100 * sum(number(event, "result_count") > 0 for event in retrievals)
                                            / len(retrievals), 2) if retrievals else 0,
            "retrieval_p95_ms": percentile([number(event, "duration_ms") for event in retrievals], 0.95),
        },
        "router": {
            "oversized_prompts": sum(event.get("event") == "slm_routed" for event in router),
            "slm_passes": sum(event.get("event") == "slm_pass_end" for event in router),
            "slm_errors": sum(event.get("event") == "slm_error" for event in router),
            "local_trims": sum(event.get("event") == "local_trim_complete" for event in router),
            "gemma_output_tokens": int(sum(number(event, "output_tokens") for event in router
                                           if event.get("event") == "slm_pass_end")),
        },
        "guardrails": dict(Counter(event.get("event") for event in guardrails)),
        "tools": {"calls": len(tools), "errors": sum(event.get("status") == "error" for event in tools)},
        "reliability": {
            "retries": sum(event.get("event") == "retry_scheduled" for event in reliability_events),
            "fallbacks": sum(event.get("event") == "fallback_start" for event in reliability_events),
            "timeouts": sum(event.get("error_type") == "TimeoutError" for event in reliability_events),
            "circuits_opened": sum(event.get("event") == "circuit_opened" for event in reliability_events),
        },
        "agents": agent_rows,
        "errors": [{"type": kind, "count": count} for kind, count in
                   Counter(event.get("error_type", "Unknown") for event in data["errors"]).most_common(10)],
    }


def write_snapshot(hours=24):
    snapshot = collect(hours)
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    temporary = SNAPSHOT.with_name(f"metrics.{os.getpid()}.{threading.get_ident()}.tmp")
    temporary.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    temporary.replace(SNAPSHOT)
    return snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()
    result = write_snapshot(max(1, args.hours))
    print(f"Snapshot: {SNAPSHOT} | API requests: {result['api']['requests']} | "
          f"LLM calls: {result['llm']['completed']}")
