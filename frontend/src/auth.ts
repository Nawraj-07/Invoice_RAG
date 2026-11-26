const KEY = "ca_agent_api_key";

export function getApiKey(): string | null {
  try {
    return sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setApiKey(value: string) {
  sessionStorage.setItem(KEY, value.trim());
}

export function clearApiKey() {
  sessionStorage.removeItem(KEY);
}

export function authHeaders(
  extra?: Record<string, string>,
): Record<string, string> {
  const headers: Record<string, string> = { ...(extra || {}) };
  const key = getApiKey();
  if (key) headers.Authorization = `Bearer ${key}`;
  return headers;
}
