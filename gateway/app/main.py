"""
CA-Agent Integration Gateway

Silent SSO for Client Portal employees. Proxies the running CA-Agent stack from
D:\\workspace\\INVOICE_RAG (UI :8080, API :8000) without modifying that repo or
portal backends.
"""

from __future__ import annotations

import json
import logging
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from itsdangerous import BadSignature, URLSafeSerializer
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("ca_agent_gateway")
logging.basicConfig(level=logging.INFO)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    # INVOICE_RAG / ca_agent containers on the host
    ca_agent_api_url: str = "http://127.0.0.1:8000"
    ca_agent_ui_url: str = "http://127.0.0.1:8080"
    ca_agent_admin_api_key: str = ""
    gateway_public_url: str = "http://localhost:8090"
    portal_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_secret: str = "dev-only-change-me"
    data_dir: str = "./data"
    session_ttl_sec: int = 60 * 60 * 12
    code_ttl_sec: int = 60


settings = Settings()
DATA = Path(settings.data_dir)
DATA.mkdir(parents=True, exist_ok=True)
MAP_FILE = DATA / "user_keys.json"
CODES_FILE = DATA / "sso_codes.json"

COOKIE_NAME = "ca_gw_session"
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",  # we decompress with aiter_bytes(); never forward raw gzip
    "host",
    "etag",
    "last-modified",
}

app = FastAPI(title="CA-Agent Gateway", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.portal_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_signer = URLSafeSerializer(settings.session_secret, salt="ca-gw-session")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def _purge_codes(codes: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    return {k: v for k, v in codes.items() if float(v.get("exp", 0)) > now}


async def _supabase_user(access_token: str) -> dict[str, Any]:
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(500, "Gateway missing SUPABASE_URL / SUPABASE_ANON_KEY")
    url = settings.supabase_url.rstrip("/") + "/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "apikey": settings.supabase_anon_key,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(url, headers=headers)
    if r.status_code != 200:
        raise HTTPException(401, "Invalid or expired portal session")
    return r.json()


async def _require_employee_or_admin(user_id: str) -> dict[str, Any]:
    if not settings.supabase_service_role_key:
        return {"role": "employee", "is_active": True}
    url = (
        settings.supabase_url.rstrip("/")
        + f"/rest/v1/profiles?id=eq.{quote(user_id)}&select=role,is_active"
    )
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(url, headers=headers)
    if r.status_code != 200:
        logger.warning("profiles lookup failed status=%s", r.status_code)
        return {"role": "employee", "is_active": True}
    rows = r.json()
    if not rows:
        raise HTTPException(403, "No portal profile for this user")
    profile = rows[0]
    if profile.get("is_active") is False:
        raise HTTPException(403, "Portal account is inactive")
    role = (profile.get("role") or "").lower()
    if role not in ("employee", "admin"):
        raise HTTPException(403, "Chatbot is limited to employees and admins")
    return profile


async def _provision_ca_key(display_name: str, label: str) -> str:
    headers = {"Content-Type": "application/json"}
    if settings.ca_agent_admin_api_key.strip():
        headers["Authorization"] = f"Bearer {settings.ca_agent_admin_api_key.strip()}"
    body = {"display_name": display_name[:120] or "Portal User", "label": label[:64]}
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(
            settings.ca_agent_api_url.rstrip("/") + "/auth/users",
            headers=headers,
            json=body,
        )
    if r.status_code >= 400:
        logger.error("CA-Agent provision failed: %s %s", r.status_code, r.text[:500])
        raise HTTPException(502, f"Could not provision CA-Agent user ({r.status_code})")
    data = r.json()
    key = data.get("api_key")
    if not key:
        raise HTTPException(502, "CA-Agent did not return an api_key")
    return key


async def _ensure_key(supabase_user_id: str, display_name: str, email: str | None) -> str:
    mapping = _load_json(MAP_FILE)
    row = mapping.get(supabase_user_id)
    if row and row.get("api_key"):
        return row["api_key"]
    label = f"portal:{supabase_user_id[:8]}"
    name = display_name or (email.split("@")[0] if email else "Portal User")
    key = await _provision_ca_key(name, label)
    mapping[supabase_user_id] = {
        "api_key": key,
        "display_name": name,
        "email": email,
        "created_at": time.time(),
    }
    _save_json(MAP_FILE, mapping)
    logger.info("Provisioned CA-Agent key for supabase_user=%s", supabase_user_id)
    return key


def _session_cookie_value(supabase_user_id: str) -> str:
    return _signer.dumps({"uid": supabase_user_id, "iat": int(time.time())})


def _read_session(request: Request) -> str | None:
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        return None
    try:
        data = _signer.loads(raw)
    except BadSignature:
        return None
    if int(time.time()) - int(data.get("iat", 0)) > settings.session_ttl_sec:
        return None
    return data.get("uid")


def _api_key_for_uid(uid: str) -> str | None:
    row = _load_json(MAP_FILE).get(uid) or {}
    return row.get("api_key")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "ca_agent_gateway",
        "ca_agent_api": settings.ca_agent_api_url,
        "ca_agent_ui": settings.ca_agent_ui_url,
        "source": "D:/workspace/INVOICE_RAG",
    }


@app.post("/auth/exchange")
async def auth_exchange(request: Request):
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Missing portal Bearer token")
    token = auth.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(401, "Missing portal Bearer token")

    user = await _supabase_user(token)
    uid = user.get("id")
    if not uid:
        raise HTTPException(401, "Invalid Supabase user")
    email = user.get("email")
    meta = user.get("user_metadata") or {}
    display = meta.get("full_name") or meta.get("name") or (email or "Portal User")

    await _require_employee_or_admin(uid)
    await _ensure_key(uid, display, email)

    code = secrets.token_urlsafe(24)
    codes = _purge_codes(_load_json(CODES_FILE))
    codes[code] = {"uid": uid, "exp": time.time() + settings.code_ttl_sec}
    _save_json(CODES_FILE, codes)

    consume = settings.gateway_public_url.rstrip("/") + f"/sso/consume?code={code}"
    # api_key is for the portal Chatbot UI (same-origin SPA calls /api with Bearer cak_).
    # consume_url remains for optional iframe embeds.
    api_key = _api_key_for_uid(uid)
    return {
        "ok": True,
        "consume_url": consume,
        "expires_in": settings.code_ttl_sec,
        "api_key": api_key,
    }


@app.get("/sso/consume")
async def sso_consume(code: str | None = None):
    if not code:
        raise HTTPException(400, "Missing code")
    codes = _purge_codes(_load_json(CODES_FILE))
    row = codes.pop(code, None)
    _save_json(CODES_FILE, codes)
    if not row:
        raise HTTPException(401, "SSO code invalid or expired — reopen Chatbot")
    uid = row["uid"]
    api_key = _api_key_for_uid(uid)
    if not api_key:
        raise HTTPException(401, "No CA-Agent mapping for user")

    # Set key on gateway origin (same origin as proxied CA-Agent SPA), then
    # enter the SPA with a cache-busting query so browsers don't reuse old gzip HTML.
    safe_key = json.dumps(api_key)
    bust = int(time.time() * 1000)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta http-equiv="Cache-Control" content="no-store"/>
  <title>Connecting CA-Agent…</title>
</head>
<body>
<script>
try {{ sessionStorage.setItem("ca_agent_api_key", {safe_key}); }} catch (e) {{}}
location.replace("/?embed=1&_={bust}");
</script>
<p>Connecting CA-Agent…</p>
</body>
</html>"""
    resp = HTMLResponse(
        content=html,
        status_code=200,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
    )
    # Production portal embeds this gateway cross-origin over HTTPS
    # (e.g. capractice.ai → ca-agent.capractice.ai). Secure + SameSite=None
    # is required for the SSO cookie inside that iframe.
    cookie_secure = settings.gateway_public_url.lower().startswith("https://")
    resp.set_cookie(
        key=COOKIE_NAME,
        value=_session_cookie_value(uid),
        httponly=True,
        samesite="none" if cookie_secure else "lax",
        secure=cookie_secure,
        max_age=settings.session_ttl_sec,
        path="/",
    )
    return resp


async def _proxy(request: Request, upstream_base: str, path: str) -> Response:
    url = upstream_base.rstrip("/") + "/" + path.lstrip("/")
    if request.url.query:
        url = url + "?" + request.url.query

    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in HOP_BY_HOP and k.lower() != "cookie"
    }
    headers["accept-encoding"] = "identity"

    uid = _read_session(request)
    if uid:
        key = _api_key_for_uid(uid)
        if key:
            headers["authorization"] = f"Bearer {key}"

    body = await request.body()
    timeout = httpx.Timeout(300.0, connect=30.0)
    client = httpx.AsyncClient(timeout=timeout)
    try:
        req = client.build_request(
            request.method,
            url,
            headers=headers,
            content=body if body else None,
        )
        # stream=False would buffer; stream=True + aiter_bytes decompresses gzip safely
        upstream = await client.send(req, stream=True)
    except httpx.RequestError as exc:
        await client.aclose()
        logger.error("Upstream error %s: %s", url, exc)
        raise HTTPException(502, f"Upstream unreachable: {exc}") from exc

    out_headers = {
        k: v
        for k, v in upstream.headers.items()
        if k.lower() not in HOP_BY_HOP
    }
    # Prevent browsers from keeping the broken gzip-without-header response.
    ctype = (upstream.headers.get("content-type") or "").lower()
    if "text/html" in ctype or "javascript" in ctype or "css" in ctype:
        out_headers["cache-control"] = "no-store, no-cache, must-revalidate"
        out_headers["pragma"] = "no-cache"

    async def stream():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        stream(),
        status_code=upstream.status_code,
        headers=out_headers,
        media_type=upstream.headers.get("content-type"),
    )


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def proxy_api(path: str, request: Request):
    return await _proxy(request, settings.ca_agent_api_url, path)


@app.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def proxy_ui(path: str, request: Request):
    return await _proxy(request, settings.ca_agent_ui_url, path)


@app.get("/")
async def proxy_ui_root(request: Request):
    return await _proxy(request, settings.ca_agent_ui_url, "/")
