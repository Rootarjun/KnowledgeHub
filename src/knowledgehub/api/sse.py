"""Small helpers for server-sent event responses."""

import json


def event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, default=str)}\n\n"
