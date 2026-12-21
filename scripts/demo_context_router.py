"""Exercise the full streaming Q&A compression path without provider calls."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledgehub.rag.streaming import answer_question_stream


class FakeCounter:
    def get_num_tokens_from_messages(self, messages):
        return sum(len(str(message.content).split()) for message in messages)


class FakeGemma:
    def __init__(self):
        self.calls = 0
        self.output_tokens = []

    def invoke(self, messages):
        self.calls += 1
        facts = "The policy requires a police report for theft claims."
        summary = (facts + " Unrelated background. " * 500) if self.calls == 1 else facts
        self.output_tokens.append(len(summary.split()))
        return SimpleNamespace(
            content=json.dumps({"chunks": [{"chunk_id": "demo-fact", "summary": summary}]}),
            usage_metadata={"input_tokens": 1200, "output_tokens": len(summary.split())},
        )


class FakeMainModel:
    def __init__(self):
        self.primary = FakeCounter()
        self.prompt = None

    def stream(self, prompt):
        self.prompt = prompt
        yield SimpleNamespace(content=json.dumps({
            "answer": "A police report is required for theft claims.",
            "citations": ["demo-fact"],
            "citation_confidence": {"demo-fact": 0.95},
            "abstained": False,
        }))


def main():
    noisy_context = "Routine unrelated filing background. " * 800
    chunks = [{
        "chunk_id": "demo-fact",
        "text": noisy_context + " The policy requires a police report for theft claims.",
        "metadata": {"document_id": "demo-policy", "source_type": "policy"},
    }]
    gemma = FakeGemma()
    main_model = FakeMainModel()
    vague_question = (
        "I am reading many general filing notes and mixed background details. " * 8
        + "What evidence does the policy require for theft claims?"
    )
    with patch("knowledgehub.rag.streaming.hybrid_search", return_value=chunks), \
         patch("knowledgehub.rag.streaming.get_llm", return_value=main_model), \
         patch("knowledgehub.router.context_router.get_compressor", return_value=gemma), \
         patch("knowledgehub.router.context_router.get_settings") as settings:
        settings.return_value.qa_prompt_token_threshold = 500
        events = list(answer_question_stream(
            vague_question,
            user_id="demo-officer", role="claims_officer",
        ))

    result = events[-1][1]
    routing_steps = [data["message"] for name, data in events if name == "router"]
    sent = "\n".join(str(message.content) for message in main_model.prompt)
    assert gemma.calls == 2, f"Expected two compression passes, got {gemma.calls}"
    assert len(sent.split()) <= 500, "Main model received an oversized prompt"
    assert "police report" in sent.lower(), "Relevant fact was lost"
    assert "Routine unrelated filing background" not in sent, "Noise survived compression"
    assert result["citations"] == ["demo-fact"]
    assert any(name == "token" for name, _ in events)
    assert any("Gemma summarization pass 1" in step for step in routing_steps)
    assert any("Gemma output:" in step for step in routing_steps)
    print(f"Gemma compression passes: {gemma.calls}")
    print(f"Gemma output tokens by pass: {gemma.output_tokens}")
    print(f"Streaming router events: {len(routing_steps)}")
    print(f"Final main-model input tokens: {len(sent.split())} / 500")
    print(f"Answer: {result['answer']}")
    print(f"Citations: {result['citations']}")
    print("PASS: noisy context compressed and relevant evidence preserved")


if __name__ == "__main__":
    main()
