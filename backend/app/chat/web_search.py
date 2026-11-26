"""Internet search for current / time-sensitive chat questions."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx

from app.core.config import settings

_AUTHORITATIVE_DOMAINS = (
    "gst.gov.in",
    "cbic.gov.in",
    "incometax.gov.in",
    "incometaxindia.gov.in",
    "rbi.org.in",
    "mca.gov.in",
    "egazette.gov.in",
    "egazette.nic.in",
    "sci.gov.in",
    "indiankanoon.org",
    "taxmann.com",
    "icai.org",
)


class SearchUnavailableError(Exception):
    """Raised when no search provider is configured or reachable."""


def search_available() -> bool:
    """Return True when a search API key is configured."""
    provider = (settings.SEARCH_PROVIDER or "").strip().lower()
    if provider in {"", "none", "off", "disabled"}:
        return False
    if provider == "tavily":
        return bool(settings.TAVILY_API_KEY)
    return False


def web_search(query: str, *, max_results: int = 5) -> list[dict]:
    """Search the public web and return normalized result dicts.

    Never invents URLs. Returns an empty list when the provider is unavailable
    or the request fails after surfacing a clear error via SearchUnavailableError
    only for hard misconfiguration; soft failures return [].
    """
    cleaned = (query or "").strip()
    if not cleaned:
        raise ValueError("Search query must not be empty.")

    if not search_available():
        raise SearchUnavailableError(
            "Live web search is not configured. "
            "Set SEARCH_PROVIDER=tavily and TAVILY_API_KEY."
        )

    provider = settings.SEARCH_PROVIDER.strip().lower()
    if provider == "tavily":
        results = _tavily_search(cleaned, max_results=max_results)
    else:
        raise SearchUnavailableError(
            f"Unsupported SEARCH_PROVIDER={provider!r}. Use 'tavily'."
        )

    return _prefer_authoritative(results)


def _tavily_search(query: str, *, max_results: int) -> list[dict]:
    timeout = float(settings.SEARCH_TIMEOUT_SECONDS)
    payload = {
        "api_key": settings.TAVILY_API_KEY,
        "query": query,
        "search_depth": "basic",
        "max_results": max(1, min(max_results, 8)),
        "include_answer": False,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post("https://api.tavily.com/search", json=payload)
    except httpx.TimeoutException as exc:
        raise SearchUnavailableError(
            f"Web search timed out after {timeout}s."
        ) from exc
    except httpx.HTTPError as exc:
        raise SearchUnavailableError(f"Web search request failed: {exc}") from exc

    if response.status_code == 429:
        raise SearchUnavailableError("Web search rate-limited by provider.")
    if response.status_code >= 400:
        raise SearchUnavailableError(
            f"Web search provider error (HTTP {response.status_code})."
        )

    data = response.json()
    raw_results = data.get("results") or []
    normalized: list[dict] = []
    for item in raw_results:
        url = (item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        domain = urlparse(url).netloc.lower().removeprefix("www.")
        normalized.append(
            {
                "title": (item.get("title") or domain or "Untitled").strip(),
                "url": url,
                "domain": domain,
                "snippet": (item.get("content") or item.get("snippet") or "")[
                    :500
                ].strip(),
                "published_date": (
                    item.get("published_date")
                    or item.get("published_at")
                    or None
                ),
                "score": item.get("score"),
            }
        )
    return normalized


def _prefer_authoritative(results: list[dict]) -> list[dict]:
    """Stable-sort so known Indian regulatory domains appear first."""

    def rank(item: dict) -> tuple[int, float]:
        domain = (item.get("domain") or "").lower()
        authoritative = any(
            domain == d or domain.endswith("." + d) for d in _AUTHORITATIVE_DOMAINS
        )
        score = float(item.get("score") or 0.0)
        return (0 if authoritative else 1, -score)

    return sorted(results, key=rank)
