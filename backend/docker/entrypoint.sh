#!/bin/sh
# CA_AGENT backend entrypoint: fix /uploads ownership once, then drop privileges.
set -eu

UPLOAD_ROOT="${UPLOAD_ROOT:-/uploads}"
APP_UID="${APP_UID:-1000}"
APP_GID="${APP_GID:-1000}"
MARKER="${UPLOAD_ROOT}/.ca_agent_uid${APP_UID}"

mkdir -p "${UPLOAD_ROOT}/quarantine"

can_write_as_appuser() {
  setpriv --reuid="${APP_UID}" --regid="${APP_GID}" --clear-groups -- \
    sh -c "test -w '${UPLOAD_ROOT}' && test -w '${UPLOAD_ROOT}/quarantine'"
}

needs_chown=0
if [ ! -f "${MARKER}" ]; then
  needs_chown=1
elif ! can_write_as_appuser; then
  needs_chown=1
fi

if [ "${needs_chown}" -eq 1 ]; then
  # Prefer shallow chown; recurse only if still not writable.
  chown "${APP_UID}:${APP_GID}" "${UPLOAD_ROOT}" "${UPLOAD_ROOT}/quarantine" 2>/dev/null || true
  if ! can_write_as_appuser; then
    chown -R "${APP_UID}:${APP_GID}" "${UPLOAD_ROOT}"
  fi
  touch "${MARKER}" 2>/dev/null || true
  chown "${APP_UID}:${APP_GID}" "${MARKER}" 2>/dev/null || true
  chmod 750 "${UPLOAD_ROOT}" 2>/dev/null || true
fi

# Drop root → appuser without requiring gosu.
if [ "$(id -u)" = "0" ]; then
  exec setpriv --reuid="${APP_UID}" --regid="${APP_GID}" --clear-groups -- "$@"
fi

exec "$@"