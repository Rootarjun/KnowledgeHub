"""Verify empty retrieval skips all LLM calls in both knowledge paths."""

from unittest.mock import patch

from knowledgehub.rag.service import answer_question
from knowledgehub.rag.streaming import answer_question_stream


def unexpected_call(*args, **kwargs):
    raise AssertionError("LLM must not run when retrieval returns no documents")


with (
    patch("knowledgehub.rag.service.hybrid_search", return_value=[]),
    patch("knowledgehub.rag.service.contextualize_query", side_effect=unexpected_call),
    patch("knowledgehub.rag.service.get_llm", side_effect=unexpected_call),
):
    result = answer_question(
        "An unrelated question", user_id="manual", role="claims_officer",
        session_id="existing_session", department="no-such-department",
    )
    assert result["abstained"] and result["citations"] == []

with (
    patch("knowledgehub.rag.streaming.hybrid_search", return_value=[]),
    patch("knowledgehub.rag.streaming.contextualize_query", side_effect=unexpected_call),
    patch("knowledgehub.rag.streaming.get_llm", side_effect=unexpected_call),
):
    events = list(answer_question_stream(
        "An unrelated question", user_id="manual", role="claims_officer",
        session_id="existing_session", department="no-such-department",
    ))
    assert events[-1][0] == "result"
    assert events[-1][1]["abstained"] and events[-1][1]["citations"] == []

print("No-document paths returned fallback without LLM calls")
