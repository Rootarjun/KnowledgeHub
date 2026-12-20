
import sys
import time
from pathlib import Path

# Allow importing knowledgehub from src/
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from knowledgehub.reliability.resilience import (
    run_with_recovery,
    breaker_for,
)

NAME = "manual-circuit-test"
attempt_count = 0


def gemini():
    global attempt_count
    attempt_count += 1
    print(f"  Gemini attempt {attempt_count}: FAILED")
    raise TimeoutError("Simulated Gemini failure")


def groq():
    print("  Switching to Groq")
    return "Groq success"


def test_circuit():
    global attempt_count

    for request in range(1, 5):
        print(f"\n========== REQUEST {request} ==========")
        attempt_count = 0
        start = time.perf_counter()

        result = run_with_recovery(
            gemini,
            groq,
            name=NAME,
            attempts=2,
            timeout=12,
            sleep=lambda seconds: (
                print(f"  Retry delay: {seconds}s"),
                time.sleep(seconds),
            ),
        )

        elapsed = time.perf_counter() - start
        breaker = breaker_for(NAME)

        print(f"Result: {result}")
        print(f"Gemini attempts: {attempt_count}")
        print(f"Circuit failures: {breaker.failures}")
        print(f"Elapsed: {elapsed:.3f}s")

    print("\nWaiting 30 seconds for recovery...")
    time.sleep(30)

    print("\n========== RECOVERY PROBE ==========")

    result = run_with_recovery(
        lambda: "Gemini recovered",
        groq,
        name=NAME,
        attempts=2,
        timeout=12,
    )

    print("Result:", result)
    print("Circuit failures:", breaker_for(NAME).failures)


if __name__ == "__main__":
    test_circuit()
