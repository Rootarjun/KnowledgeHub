from langchain_google_genai import GoogleGenerativeAIEmbeddings

from knowledgehub.config import settings


def get_embedding_model():
    return GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        google_api_key=settings.google_api_key,
    )