from functools import lru_cache

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledgehub.config.settings import get_settings
from knowledgehub.memory.session_store import get_messages


CONTEXTUALIZE_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        """
Rewrite the latest question into a standalone retrieval query.

Rules:
1. Use conversation history only to resolve references.
2. Preserve the meaning of the latest question.
3. Do not answer the question.
4. Do not invent facts.
5. If the question is already standalone, return it unchanged.
6. Return only the rewritten question.
""",
    ),
    (
        "human",
        """
Conversation history:
{history}

Latest question:
{question}
""",
    ),
])


@lru_cache(maxsize=1)
def get_contextualizer_model():
    settings = get_settings()

    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash",
        google_api_key=settings.google_api_key,
        temperature=0,
    )


def format_history(messages: list) -> str:
    return "\n".join(
        f"{message.type}: {message.content}"
        for message in messages
    )


def contextualize_query(
    question: str,
    session_id: str,
) -> str:
    if not question.strip():
        raise ValueError("Question cannot be empty")

    messages = get_messages(session_id)

    if not messages:
        return question

    chain = (
        CONTEXTUALIZE_PROMPT
        | get_contextualizer_model()
        | StrOutputParser()
    )

    rewritten = chain.invoke({
        "history": format_history(messages),
        "question": question,
    })

    return rewritten.strip() or question