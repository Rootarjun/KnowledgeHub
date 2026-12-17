import time

from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.cache.retrieval_cache import get_cache_info

question = "What photographs are required for accident damage?"

start = time.perf_counter()

first = hybrid_search(
    question,
    role="claims_officer",
    source_types=["sop"],
)

first_time = time.perf_counter() - start

start = time.perf_counter()

second = hybrid_search(
    question,
    role="claims_officer",
    source_types=["sop"],
)

second_time = time.perf_counter() - start

print("First retrieval:", round(first_time, 3), "seconds")
print("Cached retrieval:", round(second_time, 3), "seconds")

print("Same results:", first == second)
print("Cache info:", get_cache_info())