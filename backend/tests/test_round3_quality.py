"""Round 3 quality regressions (mocked LLM — avoid live API cost)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from types import SimpleNamespace

from app.chat.answer_quality import dedupe_source_banners, classify_source_label
from app.chat.calc import format_calculation_answer, try_calculate
from app.chat.citations import validate_claim_citations
from app.chat.legal_verifier import clear_registry_cache, verify_legal_claims
from app.chat.router import classify_query, is_general_recommendation
from app.chat.topic_checklists import checklist_prompt_addon


def setup_function():
    clear_registry_cache()


def test_itc_checklist_covers_reversal_and_no_bare_refusal():
    addon = checklist_prompt_addon(
        "Is invoice and payment sufficient for ITC under GST?",
        enabled=True,
    )
    assert "180-day" in addon or "Rule 37" in addon
    assert "re-availment" in addon.lower() or "reavailment" in addon.lower()
    assert "do not know from indexed firm" in addon.lower()
    assert "16(4)" in addon
    assert "17(5)" in addon


def test_first_auditor_90_day_egm_checklist():
    from app.chat.topic_checklists import first_auditor_mandatory_facts

    addon = checklist_prompt_addon(
        "First statutory auditor appointment under Section 139(6)",
        enabled=True,
    )
    facts = first_auditor_mandatory_facts()
    assert "90 days of the Board's failure" in facts
    assert "30 days" in addon
    assert "141" in addon
    assert "EGM" in addon or "extraordinary" in addon.lower()
    assert "inform the members" in facts.lower()
    assert "first AGM" in facts or "first annual general meeting" in facts.lower()


def test_tax_audit_fy_assumption_checklist():
    addon = checklist_prompt_addon(
        "When is tax audit under Section 44AB applicable?",
        enabled=True,
    )
    assert "FY" in addon or "AY" in addon
    assert "profession" in addon.lower()
    assert "statutory audit" in addon.lower()
    assert classify_query(
        "When is tax audit under Section 44AB for FY 2024-25?",
        use_llm=False,
    ) == "professional"


def test_expense_checklist_trichotomy():
    addon = checklist_prompt_addon(
        "Invoice description differs from recorded expense — misclassification?",
        enabled=True,
    )
    assert "fictitious" in addon.lower() or "unsupported" in addon.lower()
    assert "misclassification" in addon.lower()


def test_banking_inspect_checklist():
    addon = checklist_prompt_addon(
        "Banking audit bank reconciliation suspense inter-branch stale entries",
        enabled=True,
    )
    assert "ageing" in addon.lower() or "aging" in addon.lower()
    assert "inspect" in addon.lower()


def test_irrelevant_citation_dropped():
    hits = [
        {
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "page_number": 829,
            "text": "Monetary policy press interaction remarks only.",
        }
    ]
    answer = (
        "- Expense vouchers required "
        "(Guidance Note_Audit of Banks_2026.pdf, p.829)\n"
    )
    cleaned, warnings, supported = validate_claim_citations(answer, hits)
    assert "p.829" not in cleaned
    assert supported is False
    assert any("irrelevant_citation" in w for w in warnings)


def test_invalid_section_no_auto_general_penalty():
    result = verify_legal_claims(
        "CGST Section 450 imposes penalties.",
        question="Explain Section 450 of the CGST Act",
        mode="advisory",
    )
    assert result["ok"] is False
    text = result["answer"].lower()
    assert "do not assume" in text
    assert "authoritative" in text or "official" in text
    assert "imposes penalties" not in text


def test_general_recommendation_not_firm_refuse():
    q = "Give general business recommendations for inventory control"
    assert is_general_recommendation(q)
    assert classify_query(q, use_llm=False) == "professional"


def test_gst_calc_shows_split_without_heavy_legal_disclaimer():
    details = try_calculate("Calculate GST at 18% on 50000")
    assert details["result"] == "9000.00"
    formatted = format_calculation_answer(details)
    assert "CGST" in formatted and "SGST" in formatted and "IGST" in formatted
    assert "Formula" in formatted or "formula" in formatted.lower()
    assert "legal applicability" not in formatted.lower()


def test_hinglish_gst_checklist():
    addon = checklist_prompt_addon(
        "GST ITC claim karne se pehle red flags kya check karein?",
        enabled=True,
    )
    assert addon
    assert "violation" in addon.lower() or "2B" in addon or "red" in addon.lower()


def test_dedupe_source_banners():
    text = (
        "**General Knowledge** (a):\n\n"
        "**General Knowledge** (b):\n\n"
        "Body text here."
    )
    out = dedupe_source_banners(text)
    assert out.lower().count("**general knowledge**") == 1


def test_firm_grounding_requires_support():
    label, grounded = classify_source_label(
        route_source="firm_documents",
        grounded=True,
        answer="Some prose without usable cites.",
        has_firm_hits=True,
        has_web=False,
        firm_claims_supported=False,
    )
    assert label == "insufficient_evidence"
    assert grounded is False
