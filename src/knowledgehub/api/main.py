from fastapi import FastAPI

from knowledgehub.api.routes.knowledge import router as knowledge_router
from knowledgehub.api.routes.claims import router as claims_router
from knowledgehub.api.routes.reviews import router as reviews_router
from knowledgehub.api.routes.cases import router as cases_router


app = FastAPI(
    title="KnowledgeHub API",
    version="1.0.0",
)
from fastapi import Depends

from knowledgehub.api.auth import get_current_user


@app.get("/auth/me")
def current_user(user: dict = Depends(get_current_user)):
    return user

app.include_router(knowledge_router)
app.include_router(claims_router)
app.include_router(reviews_router)
app.include_router(cases_router)

