from threading import Lock

from langchain_core.chat_history import InMemoryChatMessageHistory


_histories = {}
_lock = Lock()


def get_history(session_id: str) -> InMemoryChatMessageHistory:
    if not session_id or not session_id.strip():
        raise ValueError("A valid session ID is required")

    with _lock:
        if session_id not in _histories:
            _histories[session_id] = InMemoryChatMessageHistory()

        return _histories[session_id]


def add_interaction(
    session_id: str,
    question: str,
    answer: str,
) -> None:
    history = get_history(session_id)

    with _lock:
        history.add_user_message(question)
        history.add_ai_message(answer)


def get_messages(session_id: str) -> list:
    history = get_history(session_id)

    with _lock:
        return list(history.messages)


def clear_history(session_id: str) -> None:
    history = get_history(session_id)

    with _lock:
        history.clear()