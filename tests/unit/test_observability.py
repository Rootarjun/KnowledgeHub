"""Manual or unittest smoke checks for metadata-only tracing."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from langchain_core.outputs import LLMResult
from langchain_core.tools import StructuredTool

from knowledgehub.observability import callbacks
from knowledgehub.reliability.resilience import run_with_recovery


class ObservabilityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "callbacks.jsonl"
        self.path_patch = patch.object(callbacks, "LOG_PATH", self.path)
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop()
        self.directory.cleanup()

    def events(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def test_llm_lifecycle_and_payload_redaction(self):
        handler = callbacks.ObservabilityCallbackHandler()
        success_id, failure_id = uuid4(), uuid4()
        handler.on_chat_model_start({"name": "Gemini"}, [["private prompt"]], run_id=success_id)
        handler.on_llm_new_token("private answer", run_id=success_id)
        handler.on_llm_end(LLMResult(generations=[]), run_id=success_id)
        handler.on_llm_start({"name": "Groq"}, ["private prompt"], run_id=failure_id)
        handler.on_llm_error(ValueError("secret exception detail"), run_id=failure_id)
        records = self.events()
        self.assertEqual([event["event"] for event in records],
                         ["llm_start", "llm_end", "llm_start", "llm_error"])
        self.assertEqual(records[-1]["error_type"], "ValueError")
        self.assertEqual(records[1]["streamed_chunks"], 1)
        self.assertNotIn("private", self.path.read_text(encoding="utf-8"))
        self.assertNotIn("secret", self.path.read_text(encoding="utf-8"))

    def test_tool_retriever_and_chain_callbacks(self):
        handler = callbacks.ObservabilityCallbackHandler()
        for kind, start, end, error in (
            ("tool", handler.on_tool_start, handler.on_tool_end, handler.on_tool_error),
            ("retriever", handler.on_retriever_start, handler.on_retriever_end, handler.on_retriever_error),
            ("chain", handler.on_chain_start, handler.on_chain_end, handler.on_chain_error),
        ):
            success_id, failure_id = uuid4(), uuid4()
            start({"name": kind}, "private input", run_id=success_id)
            end([] if kind == "retriever" else "private output", run_id=success_id)
            start({"name": kind}, "private input", run_id=failure_id)
            error(RuntimeError("secret"), run_id=failure_id)
        self.assertEqual(len(self.events()), 12)
        self.assertNotIn("private", self.path.read_text(encoding="utf-8"))
        self.assertNotIn("secret", self.path.read_text(encoding="utf-8"))

    def test_custom_retrieval_and_node_success_and_failure(self):
        self.assertEqual(callbacks.trace_retrieval("hybrid", lambda: [1, 2]), [1, 2])
        with self.assertRaises(ValueError):
            callbacks.trace_retrieval("hybrid", lambda: (_ for _ in ()).throw(ValueError("secret")))
        self.assertEqual(callbacks.trace_node("load", lambda state: {"ok": True})({"thread_id": "trace-1"}),
                         {"ok": True})
        with self.assertRaises(ValueError):
            callbacks.trace_node("load", lambda state: (_ for _ in ()).throw(ValueError("secret")))(
                {"thread_id": "trace-1"})
        records = self.events()
        self.assertEqual([record["event"] for record in records],
                         ["retriever_start", "retriever_end", "retriever_start", "retriever_error",
                          "node_start", "node_end", "node_start", "node_error"])
        self.assertEqual(records[4]["thread_id"], "trace-1")

    def test_langchain_tool_invocation_uses_callback(self):
        def calculate(value: int) -> int:
            """Add one to a number."""
            return value + 1

        tool = StructuredTool.from_function(calculate)
        self.assertEqual(tool.invoke({"value": 2}, config={"callbacks": [callbacks.get_callback_handler()]}), 3)
        self.assertEqual([event["event"] for event in self.events()], ["tool_start", "tool_end"])

    def test_fallback_events_do_not_contain_exception_details(self):
        def fail():
            raise ValueError("private provider detail")

        self.assertEqual(run_with_recovery(fail, lambda: "fallback", name=f"trace-{uuid4()}", attempts=1),
                         "fallback")
        event_names = [record["event"] for record in self.events()]
        self.assertEqual(event_names, ["call_error", "fallback_start", "fallback_success"])
        self.assertNotIn("private provider detail", self.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
