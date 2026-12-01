"""Safe formatting of OpenAI SDK exceptions (no secrets)."""

from __future__ import annotations

from typing import Any


def openai_error_fields(exc: BaseException) -> dict[str, Any]:
    """Extract status/type/code/message/request_id from an OpenAI SDK error."""
    status = getattr(exc, "status_code", None)
    request_id = getattr(exc, "request_id", None)
    body = getattr(exc, "body", None)
    err_type = None
    err_code = None
    err_message = None

    # Newer SDK sometimes stores the inner error dict directly as ``body``.
    if isinstance(body, dict):
        if isinstance(body.get("error"), dict):
            inner = body["error"]
        else:
            inner = body
        err_type = inner.get("type")
        err_code = inner.get("code")
        err_message = inner.get("message")

    if request_id is None:
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None) if response is not None else None
        if headers is not None:
            try:
                request_id = headers.get("x-request-id") or headers.get("X-Request-Id")
            except Exception:
                request_id = None

    return {
        "http_status": status,
        "error_type": err_type,
        "error_code": err_code,
        "error_message": (str(err_message)[:400] if err_message else None),
        "request_id": request_id,
        "exception_type": type(exc).__name__,
    }


def is_quota_exhausted(exc: BaseException) -> bool:
    fields = openai_error_fields(exc)
    code = str(fields.get("error_code") or "").lower()
    typ = str(fields.get("error_type") or "").lower()
    msg = f"{fields.get('error_message') or ''} {exc}".lower()
    if code in {"insufficient_quota", "credit_balance_exhausted", "billing_not_active"}:
        return True
    if typ == "insufficient_quota":
        return True
    return any(
        s in msg
        for s in (
            "insufficient_quota",
            "credit_balance_exhausted",
            "no credits remaining",
            "billing_not_active",
        )
    )


def format_openai_failure(operation: str, exc: BaseException) -> str:
    """Human-readable failure that preserves OpenAI status/code/request id."""
    f = openai_error_fields(exc)
    parts = [
        f"OpenAI {operation} failed",
        f"status={f.get('http_status')!s}",
        f"type={f.get('error_type')!s}",
        f"code={f.get('error_code')!s}",
    ]
    if f.get("request_id"):
        parts.append(f"request_id={f['request_id']}")
    msg = f.get("error_message") or str(exc)
    base = "; ".join(parts) + f". {msg}"
    if is_quota_exhausted(exc):
        base += (
            " Note: authentication may still work (e.g. models.list) while paid "
            "endpoints are blocked for this API key's organization/project budget. "
            "Verify billing and project limits for the key loaded from .env "
            "(process env overrides .env). Recreate Docker api/worker after .env changes."
        )
    return base
