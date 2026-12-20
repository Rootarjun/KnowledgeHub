"""Exercise the streaming API from a terminal without pytest."""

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


def read_events(client, path, auth, payload=None):
    events = []
    with client.stream("POST", path, auth=auth, json=payload) as response:
        assert response.status_code == 200, response.text
        name = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                events.append((name, json.loads(line[6:])))
    print(path, "events", [name for name, _ in events], flush=True)
    return events


def main():
    config = dotenv_values(PROJECT_ROOT / ".env")
    officer = (config["OFFICER_USERNAME"], config["OFFICER_PASSWORD"])
    with TemporaryDirectory(dir=PROJECT_ROOT / "storage") as scratch:
        reviews.DB_PATH = Path(scratch) / "reviews.sqlite"
        graph.get_settings = lambda: SimpleNamespace(
            chroma_directory=Path(scratch) / "chroma_db"
        )
        with TestClient(app) as client:
            normal = read_events(client, "/knowledge/query/stream", officer, {
                "question": "What photographs are required for accident damage?",
                "source_types": ["sop"], "top_k": 3,
            })
            assert any(name == "token" for name, _ in normal)
            assert normal[-1][0] == "result" and not normal[-1][1]["abstained"]
            outside = read_events(client, "/knowledge/query/stream", officer, {
                "question": "Who won the football match yesterday?",
                "source_types": ["sop"], "top_k": 3,
            })
            assert outside[-1][1]["abstained"]
            assert outside[-1][1]["citations"] == []
            missing = read_events(client, "/claims/CLM-9999/preliminary-assessment/stream", officer)
            assert missing[-1][1]["errors"] == ["CLAIM_NOT_FOUND"]
            review = read_events(client, "/claims/CLM-1004/submit-for-review/stream", officer)
            assert review[-1][0] == "result"
            assert review[-1][1]["review_id"]
    print("STREAMING CHECKS PASSED")


if __name__ == "__main__":
    main()
