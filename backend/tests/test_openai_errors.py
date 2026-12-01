"""Unit tests for OpenAI error formatting (no network)."""

from __future__ import annotations

from types import SimpleNamespace

from app.core.openai_errors import (
    format_openai_failure,
    is_quota_exhausted,
    openai_error_fields,
)


class _FakeRateLimit(Exception):
    def __init__(self):
        super().__init__("Error code: 429")
        self.status_code = 429
        self.request_id = "req_test"
        self.body = {
            "message": "You have no credits remaining.",
            "type": "insufficient_quota",
            "param": None,
            "code": "credit_balance_exhausted",
        }


def test_openai_error_fields_flat_body():
    exc = _FakeRateLimit()
    fields = openai_error_fields(exc)
    assert fields["http_status"] == 429
    assert fields["error_code"] == "credit_balance_exhausted"
    assert fields["error_type"] == "insufficient_quota"
    assert fields["request_id"] == "req_test"


def test_is_quota_exhausted_true():
    assert is_quota_exhausted(_FakeRateLimit()) is True


def test_format_includes_status_code_and_request_id():
    msg = format_openai_failure("embeddings.create", _FakeRateLimit())
    assert "status=429" in msg
    assert "code=credit_balance_exhausted" in msg
    assert "request_id=req_test" in msg
    assert "embeddings.create" in msg


def test_rate_limit_without_quota_code_not_treated_as_quota():
    exc = SimpleNamespace(
        status_code=429,
        request_id="req_rl",
        body={"message": "Rate limit reached", "type": "tokens", "code": "rate_limit_exceeded"},
    )
    # Attach as exception-like for isinstance? is_quota_exhausted uses fields only
    class E(Exception):
        status_code = 429
        request_id = "req_rl"
        body = {"message": "Rate limit reached", "type": "tokens", "code": "rate_limit_exceeded"}

    assert is_quota_exhausted(E("rate")) is False
