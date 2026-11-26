"""Tests for Tavily web search integration (mocked HTTP)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.chat.web_search import SearchUnavailableError, search_available, web_search


def test_search_unavailable_without_key():
    with patch("app.chat.web_search.settings") as settings:
        settings.SEARCH_PROVIDER = "tavily"
        settings.TAVILY_API_KEY = ""
        assert search_available() is False
        with pytest.raises(SearchUnavailableError):
            web_search("latest GST notifications")


def test_tavily_search_normalizes_results():
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "results": [
            {
                "title": "RBI update",
                "url": "https://www.rbi.org.in/policy",
                "content": "Policy statement",
                "published_date": "2026-02-01",
                "score": 0.7,
            },
            {
                "title": "Blog",
                "url": "https://example.com/post",
                "content": "Opinion",
                "score": 0.95,
            },
            {
                "title": "bad",
                "url": "not-a-url",
                "content": "skip",
            },
        ]
    }

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = response

    with patch("app.chat.web_search.settings") as settings, patch(
        "app.chat.web_search.httpx.Client", return_value=mock_client
    ):
        settings.SEARCH_PROVIDER = "tavily"
        settings.TAVILY_API_KEY = "tvly-test"
        settings.SEARCH_TIMEOUT_SECONDS = 10.0
        results = web_search("latest RBI policy updates", max_results=5)

    assert len(results) == 2
    assert results[0]["domain"] == "rbi.org.in"
    assert results[0]["url"].startswith("https://")
    assert results[0]["published_date"] == "2026-02-01"
    assert all(r["url"].startswith("http") for r in results)


def test_tavily_rate_limit_raises():
    response = MagicMock()
    response.status_code = 429

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.return_value = response

    with patch("app.chat.web_search.settings") as settings, patch(
        "app.chat.web_search.httpx.Client", return_value=mock_client
    ):
        settings.SEARCH_PROVIDER = "tavily"
        settings.TAVILY_API_KEY = "tvly-test"
        settings.SEARCH_TIMEOUT_SECONDS = 10.0
        with pytest.raises(SearchUnavailableError, match="rate-limited"):
            web_search("latest GST")


def test_tavily_timeout_raises():
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.post.side_effect = httpx.TimeoutException("slow")

    with patch("app.chat.web_search.settings") as settings, patch(
        "app.chat.web_search.httpx.Client", return_value=mock_client
    ):
        settings.SEARCH_PROVIDER = "tavily"
        settings.TAVILY_API_KEY = "tvly-test"
        settings.SEARCH_TIMEOUT_SECONDS = 1.0
        with pytest.raises(SearchUnavailableError, match="timed out"):
            web_search("latest GST")
