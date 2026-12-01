FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UPLOAD_ROOT=/uploads

WORKDIR /app

# Non-root user for runtime (uid 1000 matches volume ownership model)
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser \
    && mkdir -p /uploads/quarantine \
    && chown -R appuser:appuser /uploads

# System deps for PDF→Excel (Tesseract OCR, Ghostscript for Camelot Lattice)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        ghostscript \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install deps first for better layer caching when only app code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && find /usr/local -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

COPY --chown=appuser:appuser app ./app
# Legal registry used by chat legal_verifier / threshold prompts
COPY --chown=appuser:appuser data ./data
# Alembic packaging (D7.3) — do not auto-run migrations on startup
COPY --chown=appuser:appuser alembic.ini ./alembic.ini
COPY --chown=appuser:appuser migrations ./migrations

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Entrypoint starts as root only long enough to ensure /uploads ownership,
# then drops to uid 1000 via setpriv before running the CMD.
USER root
ENTRYPOINT ["/entrypoint.sh"]

EXPOSE 8000

# Healthcheck lives on the api / worker services in docker-compose.yml.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
