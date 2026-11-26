/**
 * Browser API base URL.
 *
 * Convention:
 * - Local Vite + local uvicorn:  http://127.0.0.1:8001  (.env.development)
 * - Local Vite + Compose API:    http://127.0.0.1:8000
 * - Docker Nginx frontend:       /api  (same-origin proxy → FastAPI)
 *
 * Always configure via VITE_API_URL — do not hardcode ports in components.
 */
const raw = import.meta.env.VITE_API_URL?.trim();

if (!raw) {
  throw new Error(
    "VITE_API_URL is not set. Copy frontend/.env.example to frontend/.env.development "
      + "(local API on :8001), use http://127.0.0.1:8000 for Compose API, "
      + "or build with VITE_API_URL=/api for the Nginx container.",
  );
}

export const API_URL = raw.replace(/\/$/, "");
