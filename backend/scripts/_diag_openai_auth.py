"""Safe OpenAI auth/connectivity diagnostic. Never prints secret values."""

from __future__ import annotations

import hashlib
import os
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _sha16(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _fingerprint(value: str | None) -> dict:
    if value is None:
        return {"set": False, "len": 0, "sha16": None, "has_whitespace": False}
    cleaned = value.strip()
    return {
        "set": bool(cleaned),
        "len": len(cleaned),
        "sha16": _sha16(cleaned) if cleaned else None,
        "has_whitespace": value != cleaned or any(ch.isspace() for ch in cleaned),
        "starts_sk": cleaned.startswith("sk-") if cleaned else False,
    }


def inspect_env_sources() -> dict:
    env_path = REPO / ".env"
    out: dict = {
        "repo": str(REPO),
        "env_file_exists": env_path.is_file(),
        "env_file_path": str(env_path),
        "process_env": _fingerprint(os.environ.get("OPENAI_API_KEY")),
        "dotenv": None,
        "settings": None,
        "same_process_and_settings": None,
        "same_dotenv_and_settings": None,
    }
    if env_path.is_file():
        text = env_path.read_text(encoding="utf-8", errors="replace")
        lines = [
            ln
            for ln in text.splitlines()
            if ln.strip().startswith("OPENAI_API_KEY") and not ln.strip().startswith("#")
        ]
        raw = None
        if lines and "=" in lines[-1]:
            raw = lines[-1].split("=", 1)[1].strip().strip("\"'")
        out["dotenv"] = {
            **_fingerprint(raw),
            "openai_assignment_lines": len(lines),
        }

    # Import settings the same way the app does.
    sys.path.insert(0, str(REPO / "backend"))
    from app.core.config import PROJECT_ROOT, settings
    from app.core.openai_client import reset_openai_client

    reset_openai_client()
    out["settings"] = {
        **_fingerprint(settings.OPENAI_API_KEY),
        "project_root": str(PROJECT_ROOT),
        "embedding_model": settings.EMBEDDING_MODEL,
        "embedding_dims": settings.EMBEDDING_DIMS,
        "chat_model": settings.CHAT_MODEL,
        "chat_model_simple": settings.CHAT_MODEL_SIMPLE,
    }
    out["same_process_and_settings"] = (
        out["process_env"]["sha16"] == out["settings"]["sha16"]
        if out["process_env"]["set"] and out["settings"]["set"]
        else None
    )
    if out["dotenv"] and out["dotenv"]["set"] and out["settings"]["set"]:
        out["same_dotenv_and_settings"] = (
            out["dotenv"]["sha16"] == out["settings"]["sha16"]
        )
    return out


def _exc_details(exc: BaseException) -> dict:
    details = {
        "exception_type": type(exc).__name__,
        "exception_message": str(exc)[:500],
        "http_status": getattr(exc, "status_code", None),
        "request_id": getattr(exc, "request_id", None),
        "openai_error_type": None,
        "openai_error_code": None,
        "openai_error_message": None,
        "body_keys": None,
    }
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        details["body_keys"] = sorted(body.keys())
        err = body.get("error")
        if isinstance(err, dict):
            details["openai_error_type"] = err.get("type")
            details["openai_error_code"] = err.get("code")
            details["openai_error_message"] = str(err.get("message") or "")[:400]
    # Response headers may hold request id
    response = getattr(exc, "response", None)
    if response is not None and details["request_id"] is None:
        headers = getattr(response, "headers", None) or {}
        try:
            details["request_id"] = headers.get("x-request-id") or headers.get(
                "X-Request-Id"
            )
        except Exception:
            pass
    return details


def classify(details: dict) -> str:
    status = details.get("http_status")
    code = str(details.get("openai_error_code") or "").lower()
    typ = str(details.get("openai_error_type") or "").lower()
    msg = str(details.get("openai_error_message") or details.get("exception_message") or "").lower()
    if status == 401 or code in {"invalid_api_key", "authentication_error"}:
        return "authentication_failure"
    if status == 403:
        return "permission_or_project_access_failure"
    if status == 429 and (
        code in {"insufficient_quota", "credit_balance_exhausted", "billing_not_active"}
        or "insufficient_quota" in msg
        or "credit_balance" in msg
        or "no credits remaining" in msg
        or "billing" in msg
    ):
        return "insufficient_quota_or_project_budget"
    if status == 429 or code in {"rate_limit_exceeded", "rate_limit_error"} or typ == "tokens":
        return "rate_limit"
    if status == 404 or "model" in msg and ("not found" in msg or "does not exist" in msg):
        return "invalid_model_or_endpoint"
    if "connection" in details.get("exception_type", "").lower() or "timeout" in details.get("exception_type", "").lower():
        return "network_or_timeout"
    return "other_api_error"


def probe_apis() -> dict:
    from app.core.config import settings
    from app.core.openai_client import get_openai_client, reset_openai_client

    reset_openai_client()
    result = {
        "embedding": {"ok": False},
        "chat": {"ok": False},
    }
    if not settings.OPENAI_API_KEY:
        result["embedding"] = {
            "ok": False,
            "classification": "missing_api_key",
            "model": settings.EMBEDDING_MODEL,
        }
        result["chat"] = {
            "ok": False,
            "classification": "missing_api_key",
            "model": settings.CHAT_MODEL,
        }
        return result

    client = get_openai_client(timeout=60.0)

    # Embedding probe
    emb = {
        "ok": False,
        "operation": "embeddings.create",
        "model": settings.EMBEDDING_MODEL,
        "dimensions": settings.EMBEDDING_DIMS,
    }
    try:
        resp = client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=["connectivity probe"],
            dimensions=settings.EMBEDDING_DIMS,
        )
        emb["ok"] = True
        emb["vector_len"] = len(resp.data[0].embedding) if resp.data else None
        emb["classification"] = "success"
    except Exception as exc:
        details = _exc_details(exc)
        emb.update(details)
        emb["classification"] = classify(details)
        emb["raw_exception_type"] = type(exc).__name__

    # Chat probe
    chat = {
        "ok": False,
        "operation": "chat.completions.create",
        "model": settings.CHAT_MODEL,
    }
    try:
        resp = client.chat.completions.create(
            model=settings.CHAT_MODEL,
            messages=[
                {"role": "system", "content": "Reply with exactly: ok"},
                {"role": "user", "content": "ping"},
            ],
            temperature=0,
            max_tokens=5,
        )
        chat["ok"] = True
        chat["reply_len"] = len((resp.choices[0].message.content or ""))
        chat["classification"] = "success"
    except Exception as exc:
        details = _exc_details(exc)
        chat.update(details)
        chat["classification"] = classify(details)
        chat["raw_exception_type"] = type(exc).__name__

    result["embedding"] = emb
    result["chat"] = chat
    return result


def main() -> int:
    import json

    report = {
        "env": inspect_env_sources(),
        "api": None,
        "notes": [],
    }
    try:
        report["api"] = probe_apis()
    except Exception:
        report["api"] = {
            "ok": False,
            "fatal": traceback.format_exc()[-800:],
        }

    # High-level notes (no secrets)
    env = report["env"]
    if env["process_env"]["set"] and env["dotenv"] and env["dotenv"]["set"]:
        if env["same_process_and_settings"] is False:
            report["notes"].append(
                "Process OPENAI_API_KEY differs from settings fingerprint "
                "(process env likely overrides .env)."
            )
        if env["same_dotenv_and_settings"] is False and env["process_env"]["set"]:
            report["notes"].append(
                "Settings fingerprint matches neither dotenv alone clearly; "
                "check process env precedence."
            )
        elif (
            env["dotenv"]["sha16"] != env["process_env"]["sha16"]
            and env["same_process_and_settings"]
        ):
            report["notes"].append(
                "Process environment OPENAI_API_KEY overrides .env value."
            )
    if env["settings"] and not env["settings"]["starts_sk"] and env["settings"]["set"]:
        report["notes"].append(
            "Configured key does not start with sk- after stripping; possible malformed value."
        )

    print(json.dumps(report, indent=2))
    api = report.get("api") or {}
    emb_ok = bool((api.get("embedding") or {}).get("ok"))
    chat_ok = bool((api.get("chat") or {}).get("ok"))
    return 0 if emb_ok and chat_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
