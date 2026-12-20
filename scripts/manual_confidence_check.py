"""Manually check citation confidence and abstention without pytest."""

from unittest.mock import patch

from knowledgehub.rag.service import (
    MIN_CITATION_CONFIDENCE,
    RAGAnswer,
    answer_question,
    supported_citations,
)


chunk = {"chunk_id": "SOP-1", "text": "Photographs are required for a motor claim."}
assert supported_citations(
    "What photographs are required?",
    RAGAnswer(answer="Photos", citations=["SOP-1"],
              citation_confidence={"SOP-1": 0.9}, abstained=False),
    [chunk],
) == {"SOP-1": 0.9}
assert not supported_citations(
    "What photographs are required?",
    RAGAnswer(answer="Photos", citations=["SOP-1"],
              citation_confidence={"SOP-1": MIN_CITATION_CONFIDENCE - 0.01},
              abstained=False),
    [chunk],
)
assert not supported_citations(
    "Who won the football match?",
    RAGAnswer(answer="Team A", citations=["SOP-1"],
              citation_confidence={"SOP-1": 0.99}, abstained=False),
    [chunk],
)
print("Confidence filtering passed")

for question, expect_abstain in (
    ("What photographs are required for accident damage?", False),
    ("Who won the football match yesterday?", True),
):
    result = answer_question(
        question, user_id="manual_confidence_check", role="claims_officer",
        source_types=["sop"], top_k=5,
    )
    print(question, "abstained", result["abstained"],
          "citations", result["citations"],
          "confidence", result["citation_confidence"])
    assert result["abstained"] == expect_abstain
    assert all(
        result["citation_confidence"][citation] >= MIN_CITATION_CONFIDENCE
        for citation in result["citations"]
    )
    if expect_abstain:
        assert result["citations"] == []
        assert result["citation_confidence"] == {}

with patch("knowledgehub.rag.service.generate_rag_answer", side_effect=TimeoutError):
    fallback = answer_question(
        "What photographs are required for accident damage?",
        user_id="manual_confidence_check", role="claims_officer",
        source_types=["sop"], top_k=5,
    )
assert fallback["abstained"]
assert fallback["citations"] == []
assert fallback["citation_confidence"] == {}
print("Timeout fallback has no citations")
