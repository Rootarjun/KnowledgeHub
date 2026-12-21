from functools import lru_cache

from langchain_core.output_parsers import PydanticOutputParser
from knowledgehub.prompts.evidence_specialist import EVIDENCE_SPECIALIST_PROMPT
from knowledgehub.reliability.models import get_chat_model
from knowledgehub.schemas.specialists import EvidenceFinding
from knowledgehub.security.guardrails import safe_chunks, sanitize_value
from knowledgehub.observability.logging_config import trace_agent


@lru_cache(maxsize=1)
def get_evidence_model():
    return get_chat_model()


@trace_agent("agent_evidence")
def analyze_evidence(
    claim: dict,
    evidence: list[dict],
) -> dict:
    parser = PydanticOutputParser(
        pydantic_object=EvidenceFinding
    )

    chain = EVIDENCE_SPECIALIST_PROMPT | get_evidence_model() | parser

    result = chain.invoke({
        "claim": sanitize_value(claim),
        "evidence": [
            {
                "chunk_id": item["chunk_id"],
                "text": item["text"],
            }
            for item in safe_chunks(evidence)
        ],
        "format_instructions": parser.get_format_instructions(),
    })

    valid_ids = {
        item["chunk_id"]
        for item in safe_chunks(evidence)
    }

    finding = sanitize_value(result.model_dump())

    finding["citations"] = [
        citation
        for citation in finding["citations"]
        if citation in valid_ids
    ]

    return finding
