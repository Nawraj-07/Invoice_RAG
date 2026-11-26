# Upload volume ownership and permissions

## Model

| Path | Owner | Mode | Purpose |
|------|-------|------|---------|
| `/uploads` | uid/gid `1000` (`appuser`) | `750` | Private upload root (`UPLOAD_ROOT`) |
| `/uploads/quarantine` | `1000:1000` | inherited | Rejected / suspect files |
| `/uploads/{user_id}/{doc_id}/…` | `1000:1000` | inherited | Per-document stored files |

- Firm corpus `D:\data` → `/data` remains **read-only** and is unrelated.
- Only **api** and **worker** (and beat, same image) mount `ca_agent_uploads_storage`.
- Frontend, postgres, redis, qdrant, clamav do **not** mount uploads.

## How ownership is ensured

`backend/docker/entrypoint.sh` runs as root briefly:

1. Creates `/uploads` and `quarantine` if missing.
2. Checks a marker file `.ca_agent_uid1000` and writability as uid 1000.
3. Runs `chown` **only when needed** (avoids recursive chown on every restart).
4. Drops privileges with `setpriv --reuid=1000 --regid=1000` before the process CMD.

## Fresh deploy

```powershell
docker compose up -d --build
```

No manual `chown` is required.

## Recovery note

If the volume was created as root before this entrypoint existed, the first start after rebuild will chown once and write the marker.
