from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from google.genai.errors import APIError
from langchain_google_genai._common import GoogleGenerativeAIError

from knowledgehub.api.routes.knowledge import router as knowledge_router
from knowledgehub.api.routes.claims import router as claims_router
from knowledgehub.api.routes.reviews import router as reviews_router
from knowledgehub.api.routes.cases import router as cases_router
from knowledgehub.api.auth import router as auth_router


app = FastAPI(
    title="KnowledgeHub API",
    version="1.0.0",
)


@app.exception_handler(GoogleGenerativeAIError)
@app.exception_handler(APIError)
async def google_service_error(request: Request, error: Exception):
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

