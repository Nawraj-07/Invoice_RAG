"""Round 4 targeted quality regressions (mocked LLM where needed)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.chat.legal_verifier import clear_registry_cache, verify_legal_claims
from app.chat.orchestrate import _firm_status_then_gk, _strip_gk_banners
from app.chat.router import (
    is_banking_audit_topic,
    is_itc_topic,
    rewrite_embed_query_for_topic,
)
from app.chat.topic_checklists import first_auditor_mandatory_facts
from app.chat.calc import try_calculate, format_calculation_answer
from app.chat.citations import validate_claim_citations
from app.chat.answer_quality import dedupe_source_banners


def setup_function():
    clear_registry_cache()


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=None,
    )


def test_itc_topic_and_embed_rewrite():
    q = "What are GST ITC conditions under Section 16 and Rule 37?"
    assert is_itc_topic(q)
    rewritten = rewrite_embed_query_for_topic(q)
    assert "17(5)" in rewritten or "blocked" in rewritten.lower()
    assert "180" in rewritten


def test_firm_status_then_gk_never_bare_abstention_only():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Section 16 requires invoice, receipt, tax paid, and return filing. "
        "Rule 37 covers 180-day payment with reversal and re-availment themes."
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL_COMPLEX = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = True
        result = _firm_status_then_gk(
            "ITC conditions under Section 16?",
            hits=[],
            history=None,
            usage=None,
            warnings=[],
        )
    answer = result["answer"]
    assert "Firm documents:" in answer
    assert "General Knowledge" in answer
    assert "will not invent" in answer.lower()
    # Must not be ONLY the classic abstention line.
    assert not answer.strip().startswith("I do not know from the indexed")
    assert "16" in answer or "invoice" in answer.lower()
    assert result["answer_source"] in {"general_knowledge", "mixed"}
    assert result["grounded"] is False


def test_section_139_30_and_90_day_timelines():
    facts = first_auditor_mandatory_facts()
    assert "within 30 days" in facts
    assert "90 days of the Board's failure" in facts
    assert "first annual general meeting" in facts.lower() or "first AGM" in facts
    assert "ADT-1" in facts
    assert "verif" in facts.lower()  # verify / verification


def test_banking_topic_embed_mentions_guidance_note():
    q = "Banking audit bank reconciliation suspense nostro outstanding entries"
    assert is_banking_audit_topic(q)
    rewritten = rewrite_embed_query_for_topic(q)
    assert "Guidance Note" in rewritten or "Audit of Banks" in rewritten


def test_invalid_cgst_section_no_duplicate_closer():
    result = verify_legal_claims(
        "CGST Section 450 creates a penalty.",
        question="Explain Section 450 of the CGST Act and its penalty.",
        mode="advisory",
    )
    assert result["ok"] is False
    text = result["answer"]
    # One primary note — not the same closer twice.
    assert text.lower().count("alleged contravention") <= 1
    assert "authoritative" in text.lower() or "official" in text.lower()
    assert "creates a penalty" not in text.lower()


def test_citation_relevance_and_dedupe_banners():
    hits = [
        {
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "page_number": 10,
            "text": "Bank reconciliation and suspense outstanding entries.",
        }
    ]
    cleaned, warnings, supported = validate_claim_citations(
        "- Unrelated expense claim (Guidance Note_Audit of Banks_2026.pdf, p.10)\n",
        hits,
    )
    assert supported is False or "irrelevant_citation" in str(warnings)
    dup = dedupe_source_banners(
        "**General Knowledge** (a)\n\n**General Knowledge** (b)\n\nBody"
    )
    assert dup.lower().count("**general knowledge**") == 1


def test_gst_calculation_accuracy():
    details = try_calculate("Calculate GST at 18% on 50000")
    assert details["result"] == "9000.00"
    formatted = format_calculation_answer(details)
    assert "CGST" in formatted and "IGST" in formatted
    assert "legal applicability" not in formatted.lower()


def test_strip_gk_banners():
    text = _strip_gk_banners(
        "**General Knowledge** (x):\n\nActual body about ITC."
    )
    assert text.startswith("Actual body")


def test_itc_drops_offtopic_bank_guidance_hits():
    from app.chat.orchestrate import _topic_filter_hits

    hits = [
        {
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "page_number": 871,
            "text": "Nostro reconciliation and GST compliance mention without ITC law.",
        },
        {
            "relative_path": "Audit_Tax/Audit_Tax_0004.pdf",
            "page_number": 20,
            "text": "Input tax credit under GST Section 16 conditions.",
        },
    ]
    kept = _topic_filter_hits("GST ITC conditions under Section 16", hits)
    assert len(kept) == 1
    assert "Audit_Tax" in kept[0]["relative_path"]
