FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir streamlit requests python-dotenv
COPY frontend/ /app/frontend/
RUN mkdir -p /app/data /app/storage

EXPOSE 8501
CMD ["streamlit", "run", "frontend/app.py", "--server.address", "0.0.0.0", "--server.port", "8501", "--server.baseUrlPath", "chat", "--server.headless", "true"]
