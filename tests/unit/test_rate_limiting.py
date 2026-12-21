"""Local HTTP and semaphore checks without provider calls."""

import asyncio
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import httpx

from starlette.requests import Request

from knowledgehub.api.main import app
from knowledgehub.api.rate_limit import limiter, rate_limit_key
from knowledgehub.reliability.models import ModelCapacityError, ResilientChatModel, model_slot
from scripts.demo_rate_limiting import demonstrate


class RateLimitingTests(unittest.TestCase):
    def test_account_key(self):
        request = Request({"type": "http", "method": "GET", "path": "/",
                           "headers": [], "client": ("127.0.0.1", 1234)})
        self.assertEqual(rate_limit_key(request), "ip:127.0.0.1")
        request.state.account_id = 42
        self.assertEqual(rate_limit_key(request), "account:42")

    def test_shared_ai_route_limit(self):
        asyncio.run(demonstrate())

    def test_capacity_returns_429_without_waiting(self):
        async def request_when_full():
            limiter._storage.reset()
            with patch("knowledgehub.api.auth.authenticate_user",
                       return_value={"user_id": "capacity-test", "role": "claims_officer"}), \
                 patch("knowledgehub.api.routes.knowledge.answer_question",
                       side_effect=ModelCapacityError("All 10 chat-model slots are busy")):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                             base_url="http://testserver") as client:
                    return await client.post("/knowledge/query", json={"question": "demo"},
                                             auth=("capacity-test", "unused"))

        response = asyncio.run(request_when_full())
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "1")

    def test_model_slots_release_after_invoke_and_stream(self):
        class FakeModel:
            def invoke(self, *_args, **_kwargs):
                return "done"

            def stream(self, *_args, **_kwargs):
                yield "first"
                yield "second"

        model = ResilientChatModel(FakeModel())
        with ExitStack() as stack:
            for _ in range(9):
                stack.enter_context(model_slot())
            stream = model.stream("question")
            self.assertEqual(next(stream), "first")
            with self.assertRaises(ModelCapacityError):
                model.invoke("question")
            stream.close()
            self.assertEqual(model.invoke("question"), "done")
        self.assertEqual(list(model.stream("question")), ["first", "second"])


if __name__ == "__main__":
    unittest.main()
