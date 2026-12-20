from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
import logging

from knowledgehub.rag.service import answer_question
from knowledgehub.schemas.query import (
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
)
from knowledgehub.api.auth import get_staff_user
from knowledgehub.api.sse import event
from knowledgehub.rag.streaming import answer_question_stream


router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
logger = logging.getLogger(__name__)


@router.post("/query/stream")
def stream_knowledge_query(
    request: KnowledgeQueryRequest,
    user: dict = Depends(get_staff_user),
):
    def events():
        try:
            for name, data in answer_question_stream(
                question=request.question, top_k=request.top_k,
                source_types=request.source_types, session_id=request.session_id,
                user_id=user["user_id"], role=user["role"],
                department=request.department,
                effective_date=request.effective_date, version=request.version,
            ):
                yield event(name, data)
        except Exception:
            logger.exception("Knowledge stream failed")
            yield event("error", {"message": "The answer could not be completed. Please try again."})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/query", response_model=KnowledgeQueryResponse)
def query_knowledge(
    request: KnowledgeQueryRequest,
    user: dict = Depends(get_staff_user),
):
    return answer_question(
        question=request.question,
        top_k=request.top_k,
        source_types=request.source_types,
        session_id=request.session_id,
        user_id=user["user_id"],
        role=user["role"],
        department=request.department,
        effective_date=request.effective_date,
        version=request.version,
    )
