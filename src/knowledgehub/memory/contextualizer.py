from functools import lru_cache

from langchain_core.output_parsers import StrOutputParser
from knowledgehub.prompts.query_contextualization import CONTEXTUALIZE_PROMPT
from knowledgehub.reliability.models import get_chat_model
from knowledgehub.memory.session_store import get_messages
from knowledgehub.security.guardrails import redact_text, validate_question


@lru_cache(maxsize=1)
def get_contextualizer_model():
    return get_chat_model()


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
        "history": redact_text(format_history(messages)),
        "question": validate_question(question),
    })

    try:
        return validate_question(rewritten.strip())
    except ValueError:
        return question
