"""Celery application for CA_AGENT background ingest jobs."""

from __future__ import annotations

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "ca_agent",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "purge-expired-uploads-hourly": {
            "task": "ca_agent.purge_expired_uploads",
            "schedule": 3600.0,
        },
        "mark-stuck-conversions-hourly": {
            "task": "ca_agent.mark_stuck_conversions",
            "schedule": 3600.0,
        },
    },
)
