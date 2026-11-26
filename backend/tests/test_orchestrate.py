"""Orchestrator routing path tests (mocked retrieval / search / LLM)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.chat.orchestrate import answer_question


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
    )


def _hit(**overrides) -> dict:
    base = {
        "document_id": 1,
        "relative_path": "sample_bot_hans_sumitron.pdf",
        "page_number": 1,
        "chunk_id": 10,
        "score": 0.88,
        "text": "Vendor: HANS I TECH. Invoice total 5000.",
    }
    base.update(overrides)
    return base


def test_orchestrate_general_knowledge_skips_retrieval():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="general_knowledge"
    ), patch(
        "app.chat.orchestrate.search_chunks"
    ) as search_chunks, patch(
        "app.chat.orchestrate.answer_general_knowledge",
        return_value={
            "answer": "Amitabh Bachchan is an Indian actor.",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [],
            "web_sources": [],
            "answer_type": "general_knowledge",
            "answer_source": "general_knowledge",
        },
    ) as general:
        result = answer_question("Who is Amitabh Bachchan?")

    search_chunks.assert_not_called()
    general.assert_called_once()
    assert result["answer_source"] == "general_knowledge"
    assert result["grounded"] is False
    assert result["hit_count"] == 0
    assert result["retrieval_skipped"] is True


def test_orchestrate_conversational_no_embeddings():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="conversational"
    ), patch(
        "app.chat.orchestrate.search_chunks"
    ) as search_chunks, patch(
        "app.chat.orchestrate.answer_conversational",
        return_value={
            "answer": "Hello — how can I help?",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [],
            "web_sources": [],
            "answer_type": "conversational",
            "answer_source": "conversational",
        },
    ):
        result = answer_question("Hello")

    search_chunks.assert_not_called()
    assert result["answer_source"] == "conversational"
    assert result["retrieval_skipped"] is True


def test_orchestrate_calculation_deterministic():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="calculation"
    ), patch(
        "app.chat.orchestrate.search_chunks"
    ) as search_chunks:
        result = answer_question("Calculate GST at 18% on 10000")

    search_chunks.assert_not_called()
    assert result["answer_source"] == "calculated"
    assert result["grounded"] is False
    assert result["calculation_details"]["result"] == "1800.00"
    assert result["usage"]["total_tokens"] == 0


def test_orchestrate_firm_path_uses_retrieval():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="firm_documents"
    ), patch(
        "app.chat.orchestrate.search_chunks", return_value=[_hit()]
    ), patch(
        "app.chat.orchestrate.answer_firm_documents",
        return_value={
            "answer": "Vendor is HANS I TECH.",
            "grounded": True,
            "model": "gpt-4o-mini",
            "sources": [{"relative_path": "sample_bot_hans_sumitron.pdf"}],
            "web_sources": [],
            "answer_type": "firm_documents",
            "answer_source": "firm_documents",
        },
    ):
        result = answer_question("Who is the vendor on the HANS I TECH invoice?")

    assert result["answer_source"] == "firm_documents"
    assert result["grounded"] is True
    assert result["hit_count"] == 1


def test_orchestrate_firm_insufficient_stays_insufficient():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="firm_documents"
    ), patch(
        "app.chat.orchestrate.search_chunks",
        return_value=[_hit(text="Unrelated municipal code text.")],
    ), patch(
        "app.chat.orchestrate.answer_firm_documents",
        return_value={
            "answer": "I do not know from the indexed firm documents.",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [],
            "web_sources": [],
            "answer_type": "insufficient_evidence",
            "answer_source": "insufficient_evidence",
        },
    ):
        result = answer_question("What is the turnover of our client XYZ?")

    assert result["answer_source"] == "insufficient_evidence"
    assert result["grounded"] is False


def test_orchestrate_web_invokes_search_provider():
    web = [
        {
            "title": "GST notification",
            "url": "https://www.cbic.gov.in/n1",
            "domain": "cbic.gov.in",
            "snippet": "Notification details",
            "published_date": "2026-03-01",
            "score": 0.9,
        }
    ]
    with patch(
        "app.chat.orchestrate.classify_query", return_value="web_search"
    ), patch(
        "app.chat.orchestrate.search_available", return_value=True
    ), patch(
        "app.chat.orchestrate.web_search", return_value=web
    ) as search, patch(
        "app.chat.orchestrate.answer_from_web",
        return_value={
            "answer": "See https://www.cbic.gov.in/n1",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [],
            "web_sources": web,
            "answer_type": "web",
            "answer_source": "web",
        },
    ):
        result = answer_question("Find the latest GST notifications")

    search.assert_called_once()
    assert result["answer_source"] == "web"
    assert result["web_sources"][0]["url"].startswith("https://")
    assert result["grounded"] is False


def test_orchestrate_web_without_provider_does_not_fake_browse():
    with patch(
        "app.chat.orchestrate.classify_query", return_value="web_search"
    ), patch(
        "app.chat.orchestrate.search_available", return_value=False
    ), patch(
        "app.chat.orchestrate.web_search_unavailable_message",
        return_value={
            "answer": "Live web search is not configured...",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [],
            "web_sources": [],
            "answer_type": "web",
            "answer_source": "web",
        },
    ):
        result = answer_question("What are the latest RBI policy updates?")

    assert "not configured" in result["answer"].lower() or result[
        "answer_source"
    ] == "web"
    assert result["web_sources"] == []
    assert result["grounded"] is False


def test_orchestrate_hybrid_separates_sources():
    web = [
        {
            "title": "GST",
            "url": "https://www.gst.gov.in/a",
            "domain": "gst.gov.in",
            "snippet": "amendment",
            "published_date": None,
            "score": 0.8,
        }
    ]
    with patch(
        "app.chat.orchestrate.classify_query", return_value="hybrid"
    ), patch(
        "app.chat.orchestrate.search_chunks", return_value=[_hit()]
    ), patch(
        "app.chat.orchestrate.search_available", return_value=True
    ), patch(
        "app.chat.orchestrate.web_search", return_value=web
    ), patch(
        "app.chat.orchestrate.answer_hybrid",
        return_value={
            "answer": "Public: ...\nFirm: vendor HANS I TECH",
            "grounded": False,
            "model": "gpt-4o-mini",
            "sources": [{"relative_path": "sample_bot_hans_sumitron.pdf"}],
            "web_sources": web,
            "answer_type": "hybrid",
            "answer_source": "hybrid",
        },
    ):
        result = answer_question(
            "Explain the latest GST amendment and our invoice vendor"
        )

    assert result["answer_source"] == "hybrid"
    assert result["grounded"] is False
    assert result["sources"]
    assert result["web_sources"]
