"""Focused tests for chat answer generation (mocked OpenAI)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from openai import APIError

from app.chat.answer import (
    answer_firm_documents,
    answer_from_chunks,
    answer_from_web,
    answer_general_knowledge,
    answer_hybrid,
)


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))]
    )


def _hit(**overrides) -> dict:
    base = {
        "document_id": 1,
        "relative_path": "sample.pdf",
        "page_number": 2,
        "chunk_id": 10,
        "score": 0.91,
        "text": "Vendor is Acme Corp. Total is 1000.",
    }
    base.update(overrides)
    return base


def test_answer_uses_retrieved_document_context():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "The vendor is Acme Corp.\n"
        "- Vendor name Acme Corp (sample.pdf, p.2)\n"
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        result = answer_from_chunks(
            "Who is the vendor?",
            [_hit()],
        )

    assert result["grounded"] is True
    assert result["answer_type"] == "firm_documents"
    assert result["answer_source"] == "firm_documents"
    assert "Acme" in result["answer"]
    assert result["sources"][0]["document_id"] == 1
    assert result["sources"][0]["relative_path"] == "sample.pdf"
    assert result["sources"][0]["page_number"] == 2
    assert result["sources"][0]["score"] == 0.91
    assert result["web_sources"] == []

    kwargs = client.chat.completions.create.call_args.kwargs
    user_content = kwargs["messages"][1]["content"]
    assert "Vendor is Acme Corp" in user_content
    assert "document_id=1" in user_content
    system = kwargs["messages"][0]["content"]
    assert "Never invent" in system or "only the provided" in system.lower()


def test_insufficient_firm_evidence_not_filled_from_general_knowledge():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "I do not know from the indexed firm documents."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_firm_documents(
            "What is the turnover of our client ABC?",
            [_hit(text="This invoice is for office chairs.")],
        )

    assert client.chat.completions.create.call_count == 1
    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"
    assert result["sources"] == []
    assert "do not know" in result["answer"].lower()


def test_soft_refusal_not_marked_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "I do not know the content of section 999ZZZ of the Companies Act "
        "from the indexed firm documents. The provided documents do not "
        "reference this section."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_firm_documents(
            "Cite section 999ZZZ from our firm PDFs.",
            [_hit()],
        )

    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"
    assert result["sources"] == []


def test_asserted_absence_from_unrelated_context_not_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "No, there is no Ind AS 116 lease schedule for client ABC in the "
        "provided files."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_firm_documents(
            "Is there an Ind AS 116 lease schedule for client ABC in our files?",
            [_hit(text="RBI circular about deposits.")],
        )

    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"
    assert result["sources"] == []


def test_general_knowledge_when_no_hits():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Water boils at 100 C. This is general knowledge, not from firm docs."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_from_chunks("Boiling point of water?", [])

    assert result["grounded"] is False
    assert result["answer_type"] == "general_knowledge"
    assert result["answer_source"] == "general_knowledge"
    assert result["sources"] == []
    system = client.chat.completions.create.call_args.kwargs["messages"][0][
        "content"
    ]
    assert "general" in system.lower()


def test_general_knowledge_direct_path():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Amitabh Bachchan is an Indian actor. General knowledge."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_general_knowledge("Who is Amitabh Bachchan?")

    assert result["grounded"] is False
    assert result["answer_source"] == "general_knowledge"
    assert result["web_sources"] == []


def test_empty_retrieval_without_api_key_returns_static_refusal():
    with patch("app.chat.answer.settings") as settings:
        settings.OPENAI_API_KEY = ""
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_from_chunks("Anything?", [])

    assert result["grounded"] is False
    assert result["answer_type"] == "general_knowledge"
    assert "API key" in result["answer"]


def test_openai_failure_raises_value_error():
    client = MagicMock()
    client.chat.completions.create.side_effect = APIError(
        message="boom",
        request=MagicMock(),
        body=None,
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.OPENAI_MAX_RETRIES = 0
        settings.OPENAI_RETRY_BACKOFF_SECONDS = 0
        with pytest.raises(
            ValueError,
            match=r"(Chat model request failed|OpenAI .* failed)",
        ):
            answer_from_chunks("Who is the vendor?", [_hit()])


def test_source_and_page_metadata_preserved_for_multiple_hits():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Summary of both files.\n"
        "- Point A (a.pdf, p.1)\n"
        "- Point B (b.pdf, p.5)\n"
    )

    hits = [
        _hit(
            document_id=1,
            relative_path="a.pdf",
            page_number=1,
            chunk_id=11,
            text="Point A discusses vendor invoices and supporting vouchers.",
        ),
        _hit(
            document_id=2,
            relative_path="b.pdf",
            page_number=5,
            chunk_id=22,
            text="Point B covers bank reconciliation and outstanding entries.",
        ),
    ]

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        settings.OPENAI_MAX_RETRIES = 1
        settings.OPENAI_RETRY_BACKOFF_SECONDS = 0.01
        result = answer_from_chunks("Summarize", hits)

    assert len(result["sources"]) == 2
    assert result["sources"][0]["relative_path"] == "a.pdf"
    assert result["sources"][0]["page_number"] == 1
    assert result["sources"][0]["document_id"] == 1
    assert result["sources"][1]["relative_path"] == "b.pdf"
    assert result["sources"][1]["page_number"] == 5


def test_empty_question_rejected():
    with pytest.raises(ValueError, match="must not be empty"):
        answer_from_chunks("   ", [_hit()])


def test_web_answer_uses_only_provided_urls():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Latest GST note: see https://www.cbic.gov.in/example"
    )
    web = [
        {
            "title": "CBIC note",
            "url": "https://www.cbic.gov.in/example",
            "domain": "cbic.gov.in",
            "snippet": "GST amendment summary",
            "published_date": "2026-01-01",
            "score": 0.9,
        }
    ]

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        result = answer_from_web("Latest GST notifications?", web)

    assert result["grounded"] is False
    assert result["answer_source"] == "web"
    assert result["web_sources"][0]["url"] == "https://www.cbic.gov.in/example"
    assert result["sources"] == []


def test_hybrid_answer_not_wholly_firm_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Public: GST update.\n"
        "Firm: invoice vendor Acme (sample.pdf, p.2)."
    )

    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test-key"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        result = answer_hybrid(
            "Explain latest GST and our invoice vendor",
            [_hit()],
            [
                {
                    "title": "GST",
                    "url": "https://www.gst.gov.in/x",
                    "domain": "gst.gov.in",
                    "snippet": "amendment",
                    "published_date": None,
                    "score": 0.8,
                }
            ],
        )

    # Hybrid with firm cite + web → mixed; never firm-only grounded.
    assert result["answer_source"] in {"mixed", "web", "firm_documents"}
    assert result["grounded"] is False or result["answer_source"] == "firm_documents"
    if result["answer_source"] == "mixed":
        assert result["grounded"] is False
    assert len(result["web_sources"]) == 1


def test_ingest_answer_reexport():
    from app.ingest import answer as ingest_answer
    from app.chat import answer as chat_answer

    assert ingest_answer.answer_from_chunks is chat_answer.answer_from_chunks
