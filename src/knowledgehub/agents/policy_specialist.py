from functools import lru_cache

from langchain_core.output_parsers import PydanticOutputParser
from knowledgehub.prompts.policy_specialist import POLICY_SPECIALIST_PROMPT
from knowledgehub.reliability.models import get_chat_model
from knowledgehub.schemas.specialists import PolicyFinding
from knowledgehub.security.guardrails import safe_chunks, sanitize_value
from knowledgehub.observability.logging_config import trace_agent


@lru_cache(maxsize=1)
def get_policy_model():
    return get_chat_model()


@trace_agent("agent_policy")
def analyze_policy(
    claim: dict,
    policy_result: dict,
    evidence: list[dict],
) -> dict:
    parser = PydanticOutputParser(
        pydantic_object=PolicyFinding
    )

    chain = POLICY_SPECIALIST_PROMPT | get_policy_model() | parser

    result = chain.invoke({
        "claim": sanitize_value(claim),
        "policy_result": sanitize_value(policy_result),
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
