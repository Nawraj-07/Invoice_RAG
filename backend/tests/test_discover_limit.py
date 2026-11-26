"""Validation tests for POST /ingest/discover limit bounds."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import settings
from app.main import DiscoverRequest


def test_discover_limit_default_is_one():
    req = DiscoverRequest()
    assert req.limit == 1
    assert req.dry_run is True


def test_discover_limit_valid_small():
    req = DiscoverRequest(limit=5, dry_run=True)
    assert req.limit == 5


def test_discover_limit_equal_to_maximum():
    req = DiscoverRequest(limit=settings.DISCOVER_MAX_LIMIT)
    assert req.limit == settings.DISCOVER_MAX_LIMIT


def test_discover_limit_zero_rejected():
    with pytest.raises(ValidationError):
        DiscoverRequest(limit=0)


def test_discover_limit_negative_rejected():
    with pytest.raises(ValidationError):
        DiscoverRequest(limit=-3)


def test_discover_limit_above_maximum_rejected():
    with pytest.raises(ValidationError):
        DiscoverRequest(limit=settings.DISCOVER_MAX_LIMIT + 1)


def test_discover_max_limit_configured():
    """Preview cap: below full allowlist (~1k), above small wave sizes."""
    assert settings.DISCOVER_MAX_LIMIT >= settings.INGEST_RUN_MAX_LIMIT
    assert settings.DISCOVER_MAX_LIMIT <= 500
