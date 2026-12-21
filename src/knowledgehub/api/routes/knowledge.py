from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
import logging
import time

from knowledgehub.rag.service import answer_question
from knowledgehub.schemas.query import (
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
)
from knowledgehub.api.auth import get_staff_user
from knowledgehub.api.sse import event
from knowledgehub.rag.streaming import answer_question_stream
from knowledgehub.api.rate_limit import AI_REQUEST_LIMIT, limiter
from knowledgehub.observability.logging_config import log_event


router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
logger = logging.getLogger(__name__)


@router.post("/query/stream")
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def stream_knowledge_query(
    request: Request,
    payload: KnowledgeQueryRequest,
    user: dict = Depends(get_staff_user),
):
    def events():
        started = time.perf_counter()
        status = "success"
        try:
            for name, data in answer_question_stream(
                question=payload.question, top_k=payload.top_k,
                source_types=payload.source_types, session_id=payload.session_id,
                user_id=user["user_id"], role=user["role"],
                department=payload.department,
                effective_date=payload.effective_date, version=payload.version,
            ):
                yield event(name, data)
        except Exception as error:
            status = "error"
            log_event("backend", "knowledge_stream_error", level=logging.ERROR,
                      error_type=type(error).__name__)
            yield event("error", {"message": "The answer could not be completed. Please try again."})
        finally:
            log_event("backend", "stream_end", route="/knowledge/query/stream",
                      status=status, duration_ms=round((time.perf_counter() - started) * 1000, 2))

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/query", response_model=KnowledgeQueryResponse)
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def query_knowledge(
    request: Request,
    payload: KnowledgeQueryRequest,
    user: dict = Depends(get_staff_user),
):
    return answer_question(
        question=payload.question,
        top_k=payload.top_k,
        source_types=payload.source_types,
        session_id=payload.session_id,
        user_id=user["user_id"],
        role=user["role"],
        department=payload.department,
        effective_date=payload.effective_date,
        version=payload.version,
    )
