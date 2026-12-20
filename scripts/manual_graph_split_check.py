"""Check that assessment stops and review submission remains resumable."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from dotenv import dotenv_values
from fastapi.testclient import TestClient

from knowledgehub.api.main import app
from knowledgehub.config.settings import PROJECT_ROOT
from knowledgehub.services import reviews
from knowledgehub.workflows import graph


def stream_result(client, path, auth):
    response = client.post(path, auth=auth)
    assert response.status_code == 200, response.text
    results = [json.loads(line[6:]) for line in response.text.splitlines()
               if line.startswith("data: ")]
    return results[-1]


def review_count():
    reviews.initialize_review_db()
    with reviews.get_connection() as connection:
        return connection.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]


def main():
    config = dotenv_values(PROJECT_ROOT / ".env")
    officer = (config["OFFICER_USERNAME"], config["OFFICER_PASSWORD"])
    reviewer = (config["REVIEWER_USERNAME"], config["REVIEWER_PASSWORD"])
    with TemporaryDirectory(dir=PROJECT_ROOT / "storage") as scratch:
        reviews.DB_PATH = Path(scratch) / "reviews.sqlite"
        graph.get_settings = lambda: SimpleNamespace(
            chroma_directory=Path(scratch) / "chroma_db"
        )
        with TestClient(app) as client:
            assert review_count() == 0
            regular = client.post("/claims/CLM-1004/preliminary-assessment", auth=officer)
            assert regular.status_code == 200, regular.text
            assert regular.json()["estimate"]
            assert review_count() == 0
            print("Regular assessment ended without review")

            streamed = stream_result(
                client, "/claims/CLM-1004/preliminary-assessment/stream", officer
            )
            assert streamed["estimate"]
            assert review_count() == 0
            print("Streaming assessment ended without review")

            submitted = client.post("/claims/CLM-1004/submit-for-review", auth=officer)
            assert submitted.status_code == 200, submitted.text
            review_id = submitted.json()["review_id"]
            assert review_count() == 1
            print("Regular submission created review")

            decision = client.post(
                f"/reviews/{review_id}/decision", auth=reviewer,
                json={"decision": "approve", "sanctioned_amount": 5000},
            )
            assert decision.status_code == 200, decision.text
            assert decision.json()["final_status"] == "approved_for_next_step"
            print("Review resumed and approved")

            streamed_review = stream_result(
                client, "/claims/CLM-1004/submit-for-review/stream", officer
            )
            assert streamed_review["review_id"]
            assert review_count() == 2
            print("Streaming submission created review")

    print("GRAPH SPLIT CHECK PASSED")


if __name__ == "__main__":
    main()
