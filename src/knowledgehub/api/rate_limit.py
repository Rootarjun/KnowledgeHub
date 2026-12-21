"""Per-account moving-window limits for expensive AI endpoints."""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


AI_REQUEST_LIMIT = "10/minute"


def rate_limit_key(request: Request) -> str:
    account_id = getattr(request.state, "account_id", None)
    return f"account:{account_id}" if account_id is not None else f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=rate_limit_key, strategy="moving-window")
