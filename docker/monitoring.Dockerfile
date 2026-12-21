FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir streamlit pandas
COPY monitoring/ /app/monitoring/
RUN mkdir -p /app/logs /app/monitoring/tmp

EXPOSE 8502
CMD ["streamlit", "run", "monitoring/dashboard.py", "--server.address", "0.0.0.0", "--server.port", "8502", "--server.baseUrlPath", "monitor", "--server.headless", "true"]
