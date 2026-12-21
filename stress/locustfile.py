"""Load the live API with authenticated, representative AI requests.

Set STRESS_ACCOUNTS to comma-separated username:password pairs. Review
submission is opt-in because each call creates a database record.
"""

import os
from itertools import cycle
from threading import Lock

from locust import HttpUser, between, task


def _accounts():
    raw = os.getenv("STRESS_ACCOUNTS", "")
    accounts = [tuple(item.strip().split(":", 1)) for item in raw.split(",") if ":" in item]
    if not accounts:
        raise RuntimeError("Set STRESS_ACCOUNTS=username:password before starting Locust")
    return accounts


_account_cycle = cycle(_accounts())
_account_lock = Lock()
CLAIM_ID = os.getenv("STRESS_CLAIM_ID", "CLM-1004")
QUESTION = os.getenv("STRESS_QUESTION", "What is the claim assessment SOP?")
INCLUDE_REVIEWS = os.getenv("STRESS_INCLUDE_REVIEWS", "0") == "1"


class KnowledgeHubUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        with _account_lock:
            self.auth = next(_account_cycle)

    def _post(self, path, name, payload=None, streaming=False):
        with self.client.post(
            path, name=name, json=payload, auth=self.auth, timeout=180,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")
                return
            if streaming:
                body = response.text
                if "event: error" in body or "event: result" not in body:
                    response.failure("Stream failed or ended without a result")
            else:
                try:
                    result = response.json()
                except ValueError:
                    response.failure("Invalid JSON response")
                    return
                if result.get("status") == "error" or result.get("errors"):
                    response.failure("Workflow returned an error")

    @task(3)
    def knowledge_query(self):
        self._post("/knowledge/query", "knowledge/query", {"question": QUESTION})

    @task(2)
    def knowledge_stream(self):
        self._post("/knowledge/query/stream", "knowledge/query/stream",
                   {"question": QUESTION}, streaming=True)

    @task(2)
    def preliminary_assessment(self):
        self._post(f"/claims/{CLAIM_ID}/preliminary-assessment",
                   "claims/preliminary-assessment")

    @task(1)
    def preliminary_assessment_stream(self):
        self._post(f"/claims/{CLAIM_ID}/preliminary-assessment/stream",
                   "claims/preliminary-assessment/stream", streaming=True)

    @task(1)
    def submit_for_review(self):
        self._post(f"/claims/{CLAIM_ID}/submit-for-review",
                   "claims/submit-for-review")

    @task(1)
    def submit_for_review_stream(self):
        self._post(f"/claims/{CLAIM_ID}/submit-for-review/stream",
                   "claims/submit-for-review/stream", streaming=True)


if not INCLUDE_REVIEWS:
    KnowledgeHubUser.tasks = [
        task for task in KnowledgeHubUser.tasks
        if task.__name__ not in {"submit_for_review", "submit_for_review_stream"}
    ]
