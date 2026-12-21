"""Demonstrate the 10-call model cap using a fake model, without API calls."""

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledgehub.reliability.models import MAX_ACTIVE_LLM_CALLS, ModelCapacityError, ResilientChatModel


def main():
    release = threading.Event()
    all_started = threading.Event()
    lock = threading.Lock()
    active = 0
    peak = 0

    class FakeModel:
        def invoke(self, *_args, **_kwargs):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                if active == MAX_ACTIVE_LLM_CALLS:
                    all_started.set()
            try:
                release.wait(timeout=5)
                return "done"
            finally:
                with lock:
                    active -= 1

    model = ResilientChatModel(FakeModel())
    with ThreadPoolExecutor(max_workers=MAX_ACTIVE_LLM_CALLS) as executor:
        futures = [executor.submit(model.invoke, "demo") for _ in range(MAX_ACTIVE_LLM_CALLS)]
        assert all_started.wait(timeout=5), "Ten model calls did not start"
        try:
            model.invoke("eleventh")
        except ModelCapacityError:
            rejected = True
        else:
            rejected = False
        finally:
            release.set()
        assert all(future.result() == "done" for future in futures)
    print(f"Peak active calls: {peak}; eleventh rejected immediately: {rejected}")
    assert peak == MAX_ACTIVE_LLM_CALLS and rejected


if __name__ == "__main__":
    main()
