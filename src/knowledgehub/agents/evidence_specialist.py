from functools import lru_cache

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from knowledgehub.reliability.models import get_chat_model
from knowledgehub.schemas.specialists import EvidenceFinding


PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are an insurance claim evidence specialist.

Analyze the claim evidence using only the supplied claim data
and SOP passages.

Rules:
1. Identify evidence required by the SOPs.
2. Compare required evidence with evidence_present and evidence_missing.
3. Do not invent evidence.
4. Do not decide policy coverage.
5. Do not approve or reject claims.
6. Cite only supplied SOP chunk IDs.
7. Distinguish mandatory evidence from conditional evidence.
8. If a requirement is conditional, explain what must be verified.
9. Recommend the next operational step.

{format_instructions}
""",
    ),
    (
        "human",
        """
Claim:
{claim}

SOP evidence:
{evidence}
""",
    ),
])


@lru_cache(maxsize=1)
def get_evidence_model():
    return get_chat_model()


def analyze_evidence(
    claim: dict,
    evidence: list[dict],
) -> dict:
    parser = PydanticOutputParser(
        pydantic_object=EvidenceFinding
    )

    chain = PROMPT | get_evidence_model() | parser

    result = chain.invoke({
        "claim": claim,
        "evidence": [
            {
                "chunk_id": item["chunk_id"],
                "text": item["text"],
            }
            for item in evidence
        ],
        "format_instructions": parser.get_format_instructions(),
    })

    valid_ids = {
        item["chunk_id"]
        for item in evidence
    }

    finding = result.model_dump()

    finding["citations"] = [
        citation
        for citation in finding["citations"]
        if citation in valid_ids
    ]

    return finding
