"""Probe embedding variants and whether gpt-4o-mini is available. No secrets."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))


def details(exc) -> dict:
    body = getattr(exc, "body", None)
    out = {
        "exception_type": type(exc).__name__,
        "status": getattr(exc, "status_code", None),
        "request_id": getattr(exc, "request_id", None),
        "message": str(exc)[:400],
        "body": body if isinstance(body, dict) else None,
    }
    return out


def main() -> int:
    from app.core.config import settings
    from app.core.openai_client import get_openai_client, reset_openai_client

    reset_openai_client()
    client = get_openai_client(timeout=60.0)
    report = {"probes": []}

    # Is chat model present?
    try:
        ids = {m.id for m in client.models.list()}
        report["model_present"] = {
            "embedding": settings.EMBEDDING_MODEL in ids,
            "chat": settings.CHAT_MODEL in ids,
            "total_models": len(ids),
        }
    except Exception as exc:
        report["model_present"] = {"error": details(exc)}

    probes = [
        ("embed_with_dimensions", lambda: client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=["probe"],
            dimensions=settings.EMBEDDING_DIMS,
        )),
        ("embed_without_dimensions", lambda: client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=["probe"],
        )),
        ("chat_gpt4o_mini", lambda: client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=3,
            temperature=0,
        )),
    ]

    for name, fn in probes:
        item = {"name": name, "ok": False}
        try:
            resp = fn()
            item["ok"] = True
            if name.startswith("embed"):
                item["dims"] = len(resp.data[0].embedding)
            else:
                item["reply"] = (resp.choices[0].message.content or "")[:40]
        except Exception as exc:
            item.update(details(exc))
        report["probes"].append(item)

    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
