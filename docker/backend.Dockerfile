FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src:/app
WORKDIR /app

COPY docker/backend-requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && python -m spacy download en_core_web_sm

COPY src/ /app/src/
COPY scripts/demo_workflow.py scripts/migrate_policies_to_sqlite.py scripts/migrate_claims_to_sqlite.py scripts/migrate_users_to_sqlite.py scripts/ingest_all.py /app/scripts/
RUN mkdir -p /app/data /app/storage /app/logs

EXPOSE 8000
CMD ["uvicorn", "knowledgehub.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--root-path", "/api", "--proxy-headers", "--forwarded-allow-ips", "*"]
