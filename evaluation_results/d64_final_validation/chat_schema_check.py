"""OpenAPI /chat schema compatibility check (run inside api container)."""
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
schema = c.get("/openapi.json").json()
chat = schema["paths"]["/chat"]["post"]
body = chat["requestBody"]["content"]["application/json"]["schema"]
ref = body.get("$ref", "").split("/")[-1]
comp = schema["components"]["schemas"].get(ref, {})
props = sorted((comp.get("properties") or {}).keys())
resp = (
    chat["responses"]
    .get("200", {})
    .get("content", {})
    .get("application/json", {})
    .get("schema", {})
)
rref = resp.get("$ref", "").split("/")[-1]
rcomp = schema["components"]["schemas"].get(rref, {})
rprops = sorted((rcomp.get("properties") or {}).keys())
print({"request_fields": props, "response_fields": rprops, "paths": sorted(schema["paths"])})
