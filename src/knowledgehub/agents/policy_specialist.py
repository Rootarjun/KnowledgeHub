from functools import lru_cache

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledgehub.config.settings import get_settings
from knowledgehub.schemas.specialists import PolicyFinding


PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are a motor insurance policy specialist.

Analyze only the supplied claim facts and policy passages.

Rules:
1. Identify applicable clauses, exclusions and conflicts.
2. Cite only supplied chunk IDs.
3. Do not invent coverage rules.
4. Do not calculate repair estimates.
5. Do not approve or reject claims.
6. Treat deterministic policy tool results as authoritative.
7. Report uncertainty when evidence is insufficient.

{format_instructions}
""",
    ),
    (
        "human",
        """
Claim:
{claim}

Policy result:
{policy_result}

Policy evidence:
{evidence}
""",
    ),
])


@lru_cache(maxsize=1)
def get_policy_model():
    settings = get_settings()

    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        google_api_key=settings.google_api_key,
        temperature=0,
    )


def analyze_policy(
    claim: dict,
    policy_result: dict,
    evidence: list[dict],
) -> dict:
    parser = PydanticOutputParser(
        pydantic_object=PolicyFinding
    )

    chain = PROMPT | get_policy_model() | parser

    result = chain.invoke({
        "claim": claim,
        "policy_result": policy_result,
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