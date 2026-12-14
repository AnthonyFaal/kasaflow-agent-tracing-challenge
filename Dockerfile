FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Only the application package is copied; .dockerignore keeps .env, tests and docs out of the image.
COPY kasaflow ./kasaflow
RUN adduser --disabled-password --gecos "" appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'))" || exit 1
# Secrets (GROQ_API_KEY, SENTRY_DSN) are supplied at runtime by the host, never baked into the image.
CMD ["sh", "-c", "uvicorn kasaflow.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
