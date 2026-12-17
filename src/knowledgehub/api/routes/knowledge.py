from fastapi import APIRouter, Depends

from knowledgehub.config.settings import get_settings
from knowledgehub.rag.service import answer_question
from knowledgehub.schemas.query import (
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
)
from knowledgehub.api.auth import get_current_user


router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


def get_current_user():
    settings = get_settings()

    return {
        "user_id": settings.app_user_id,
        "role": settings.app_user_role,
    }


@router.post("/query", response_model=KnowledgeQueryResponse)
def query_knowledge(
    request: KnowledgeQueryRequest,
    user: dict = Depends(get_current_user),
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