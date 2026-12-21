"""Demonstrate the shared AI-route limit without external model calls."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledgehub.api.main import app
from knowledgehub.api.rate_limit import AI_REQUEST_LIMIT, limiter


RESULT = {"answer": "Demo answer", "citations": [], "citation_confidence": {},
          "retrieved_chunks": [], "abstained": False, "rewritten_query": "demo",
          "applied_filters": {}}


async def demonstrate():
    print("Starting local rate-limit demo", flush=True)
    limiter._storage.reset()
    transport = httpx.ASGITransport(app=app)
    with patch("knowledgehub.api.auth.authenticate_user",
               side_effect=lambda name, password: {"user_id": name, "role": "claims_officer"}), \
         patch("knowledgehub.api.routes.knowledge.answer_question", return_value=RESULT), \
         patch("knowledgehub.api.routes.knowledge.answer_question_stream",
               side_effect=lambda **kwargs: iter([("result", RESULT)])):
        print("Creating ASGI client", flush=True)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            statuses = []
            for index in range(11):
                path = "/knowledge/query" if index % 2 == 0 else "/knowledge/query/stream"
                print(f"Request {index + 1}: {path}", flush=True)
                response = await client.post(path, json={"question": "demo"}, auth=("demo-officer", "unused"))
                statuses.append(response.status_code)
            other = await client.post("/knowledge/query", json={"question": "demo"},
                                      auth=("other-officer", "unused"))
            claim = await client.post("/claims/CLM-1001/preliminary-assessment",
                                      auth=("demo-officer", "unused"))
    print(f"Limit: {AI_REQUEST_LIMIT} per account across AI routes")
    print(f"First account status codes: {statuses}")
    print(f"Second account first request: {other.status_code}")
    print(f"Same account claim-assessment request: {claim.status_code}")
    assert statuses == [200] * 10 + [429] and other.status_code == 200
    assert claim.status_code == 429


if __name__ == "__main__":
    asyncio.run(demonstrate())
