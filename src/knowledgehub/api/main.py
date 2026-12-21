from fastapi import FastAPI, Request
import logging
import time
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from google.genai.errors import APIError
from langchain_google_genai._common import GoogleGenerativeAIError

from knowledgehub.api.routes.knowledge import router as knowledge_router
from knowledgehub.api.routes.claims import router as claims_router
from knowledgehub.api.routes.reviews import router as reviews_router
from knowledgehub.api.routes.cases import router as cases_router
from knowledgehub.api.auth import router as auth_router
from knowledgehub.api.rate_limit import limiter
from knowledgehub.reliability.models import ModelCapacityError
from knowledgehub.observability.logging_config import configure_logging, log_event


app = FastAPI(
    title="KnowledgeHub API",
    version="1.0.0",
)
configure_logging()


@app.middleware("http")
async def log_http_request(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        log_event("backend", "request_error", level=logging.ERROR,
                  method=request.method,
                  route=getattr(request.scope.get("route"), "path", "<unmatched>"),
                  error_type=type(error).__name__)
        raise
    log_event("backend", "request_end",
              level=logging.ERROR if response.status_code >= 500 else logging.INFO,
              method=request.method,
              route=getattr(request.scope.get("route"), "path", "<unmatched>"),
              status_code=response.status_code,
              error_type=f"HTTP_{response.status_code}" if response.status_code >= 400 else None,
              duration_ms=round((time.perf_counter() - started) * 1000, 2))
    return response
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(ModelCapacityError)
async def model_capacity_error(request: Request, error: ModelCapacityError):
    log_event("backend", "model_capacity_error", level=logging.ERROR,
              error_type=type(error).__name__)
    return JSONResponse(status_code=429, content={"detail": str(error)},
                        headers={"Retry-After": "1"})


@app.exception_handler(GoogleGenerativeAIError)
@app.exception_handler(APIError)
async def google_service_error(request: Request, error: Exception):
    log_event("backend", "google_service_error", level=logging.ERROR,
              error_type=type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": f"Google AI request failed: {error}"},
    )
from fastapi import Depends

from knowledgehub.api.auth import get_current_user


@app.get("/auth/me")
def current_user(user: dict = Depends(get_current_user)):
    return user

app.include_router(knowledge_router)
app.include_router(auth_router)
app.include_router(claims_router)
app.include_router(reviews_router)
app.include_router(cases_router)

