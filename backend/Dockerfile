FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Non-root user for runtime (created before COPY so ownership is simple)
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser

# Install deps first for better layer caching when only app code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && find /usr/local -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

COPY --chown=appuser:appuser app ./app
# Legal registry used by chat legal_verifier / threshold prompts
COPY --chown=appuser:appuser data ./data

USER appuser

EXPOSE 8000

# Healthcheck lives on the api / worker services in docker-compose.yml.
# Do not bake HEALTHCHECK here: api and worker share this image with different processes.

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
