"""Extended safe OpenAI diagnostics: org/project env + models.list probe."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))


def fp(name: str) -> dict:
    v = os.environ.get(name)
    # also check settings/.env via dotenv parse
    env_path = REPO / ".env"
    dotenv_val = None
    if env_path.is_file():
        for ln in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ln.strip()
            if s.startswith(name + "=") and not s.startswith("#"):
                dotenv_val = s.split("=", 1)[1].strip().strip("\"'")
    out = {
        "name": name,
        "process_set": bool(v and str(v).strip()),
        "dotenv_set": bool(dotenv_val),
    }
    if dotenv_val:
        out["dotenv_len"] = len(dotenv_val)
        out["dotenv_sha16"] = hashlib.sha256(dotenv_val.encode()).hexdigest()[:16]
    if v and str(v).strip():
        out["process_len"] = len(str(v).strip())
        out["process_sha16"] = hashlib.sha256(str(v).strip().encode()).hexdigest()[:16]
    return out


def main() -> int:
    from app.core.config import settings
    from app.core.openai_client import get_openai_client, reset_openai_client

    report = {
        "org_project_env": [
            fp("OPENAI_API_KEY"),
            fp("OPENAI_ORG_ID"),
            fp("OPENAI_ORGANIZATION"),
            fp("OPENAI_PROJECT"),
            fp("OPENAI_PROJECT_ID"),
        ],
        "models_list": None,
        "me_or_org": None,
    }

    reset_openai_client()
    client = get_openai_client(timeout=60.0)

    # models.list — sometimes clearer than embeddings for auth vs quota
    try:
        models = client.models.list()
        ids = [m.id for m in list(models)[:5]]
        report["models_list"] = {"ok": True, "sample_count": len(ids), "sample_ids": ids}
    except Exception as exc:
        body = getattr(exc, "body", None)
        report["models_list"] = {
            "ok": False,
            "exception_type": type(exc).__name__,
            "status": getattr(exc, "status_code", None),
            "message": str(exc)[:400],
            "body": body if isinstance(body, dict) else None,
            "request_id": getattr(exc, "request_id", None),
        }

    # Check whether default client has org/project attributes set
    report["client_attrs"] = {
        "has_organization": bool(getattr(client, "organization", None)),
        "has_project": bool(getattr(client, "project", None)),
        "organization_set": getattr(client, "organization", None) is not None,
        "project_set": getattr(client, "project", None) is not None,
    }

    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
