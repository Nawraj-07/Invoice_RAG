"""Round 1 benchmark failure regressions (mocked LLM — no live API cost)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.chat.answer import answer_firm_documents, answer_professional
from app.chat.answer_quality import classify_source_label, completeness_issues
from app.chat.calc import format_calculation_answer, try_calculate
from app.chat.citations import claim_supports_hit, validate_claim_citations
from app.chat.legal_verifier import (
    clear_registry_cache,
    verify_legal_claims,
)
from app.chat.router import classify_query, is_general_recommendation
from app.chat.topic_checklists import checklist_prompt_addon


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=None,
    )


def _hit(**overrides) -> dict:
    base = {
        "document_id": 1,
        "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
        "page_number": 829,
        "chunk_id": 10,
        "score": 0.88,
        "text": "Media interactions and press notes about monetary policy.",
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _clear_registry():
    clear_registry_cache()
    yield
    clear_registry_cache()


# --- Q1 citation relevance ---


def test_q1_irrelevant_citation_dropped():
    hits = [
        _hit(
            page_number=829,
            text="Media interactions with journalists about policy stance.",
        ),
        _hit(
            relative_path="raw/Rag/expense_audit_manual.pdf",
            page_number=12,
            text=(
                "Expense recognition requires supporting vouchers and "
                "evidence of misclassification risks at cut-off."
            ),
        ),
    ]
    answer = (
        "- Confirm expense vouchers and supporting documents "
        "(expense_audit_manual.pdf, p.12)\n"
        "- Bank press guidance applies "
        "(Guidance Note_Audit of Banks_2026.pdf, p.829)\n"
    )
    cleaned, warnings, supported = validate_claim_citations(answer, hits)
    assert "expense_audit_manual.pdf, p.12" in cleaned
    assert "p.829" not in cleaned
    assert any("irrelevant_citation" in w for w in warnings)
    assert supported is True


def test_claim_supports_hit_requires_overlap():
    claim = "Expense misclassification needs supporting vouchers"
    assert claim_supports_hit(
        claim,
        "Expense recognition and supporting vouchers for misclassification",
    )
    assert not claim_supports_hit(
        claim,
        "Nostro account outstanding entries in foreign branches",
    )


# --- Q9 general recommendations ---


def test_q9_general_recommendation_routes_professional():
    q = "Give general business recommendations to improve cash flow."
    assert is_general_recommendation(q)
    assert classify_query(q, use_llm=False) == "professional"


def test_q9_professional_answer_not_firm_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Improve collections, forecast cash, and review working capital."
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL_COMPLEX = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        result = answer_professional(
            "Give general business recommendations for a trading firm."
        )
    assert result["answer_source"] == "general_knowledge"
    assert result["grounded"] is False
    assert "general knowledge" in result["answer"].lower()


# --- Mixed / insufficient ---


def test_mixed_and_insufficient_source_labels():
    label, grounded = classify_source_label(
        route_source="firm_documents",
        grounded=True,
        answer="Firm policy X. **General Knowledge**: market tip.",
        has_firm_hits=True,
        has_web=False,
        firm_claims_supported=True,
    )
    assert label == "mixed"
    assert grounded is False

    label2, g2 = classify_source_label(
        route_source="firm_documents",
        grounded=True,
        answer="I do not know from the indexed firm documents.",
        has_firm_hits=True,
        has_web=False,
        firm_claims_supported=False,
    )
    assert label2 == "insufficient_evidence"
    assert g2 is False


# --- Q4 tax audit ---


def test_q4_tax_audit_routes_professional():
    q = "When is tax audit under Section 44AD / 44AB applicable for FY 2024-25?"
    assert classify_query(q, use_llm=False) == "professional"


def test_q4_44ad_not_hard_blocked_in_advisory():
    answer = (
        "Under Income-tax Act, 1961 Section 44AD, eligible businesses may "
        "use presumptive taxation (confirm current thresholds with a CA)."
    )
    result = verify_legal_claims(
        answer, retrieved_texts=[], question=answer, mode="advisory"
    )
    assert result["ok"] is True
    assert "44AD" in result["answer"] or "44ad" in result["answer"].lower()


def test_q4_44ad_known_in_registry_strict():
    answer = "Income-tax Act Section 44AD provides a presumptive scheme."
    result = verify_legal_claims(
        answer, retrieved_texts=[], question=answer, mode="strict"
    )
    assert result["ok"] is True


# --- Q5 first auditor ---


def test_q5_first_auditor_routes_and_checklist():
    q = "How is the first statutory auditor of a company appointed under Section 139?"
    assert classify_query(q, use_llm=False) == "professional"
    addon = checklist_prompt_addon(q, enabled=True)
    assert "139(6)" in addon
    from app.chat.topic_checklists import first_auditor_mandatory_facts

    facts = first_auditor_mandatory_facts()
    assert "90 days" in addon and "90 days of the Board's failure" in facts
    assert "inform" in addon.lower() and "members" in addon.lower()
    assert "Directors) Rules" in addon or "director appointment" in addon.lower()
    assert "first AGM" in facts or "first annual general meeting" in facts.lower()


# --- Q3 ITC checklist ---


def test_q3_itc_checklist_covers_key_themes():
    addon = checklist_prompt_addon(
        "What are GST ITC conditions under Section 16?", enabled=True
    )
    assert "16(4)" in addon
    assert "17(5)" in addon
    assert "GSTR-2B" in addon or "2B" in addon
    assert "180-day" in addon or "Rule 37" in addon


# --- Q6 banking checklist ---


def test_q6_banking_checklist():
    addon = checklist_prompt_addon(
        "Banking audit: bank reconciliation, nostro and suspense accounts",
        enabled=True,
    )
    assert "nostro" in addon.lower()
    assert "suspense" in addon.lower()
    assert "RBI" in addon


# --- Q7 invalid CGST section ---


def test_q7_cgst_450_blocked_without_asserting_125_always_applies():
    result = verify_legal_claims(
        "CGST Act Section 450 imposes a general penalty like Section 125. "
        "Section 450 deals with penalties for GST offences.",
        retrieved_texts=[],
        question="Explain Section 450 of the CGST Act and its penalty.",
        mode="advisory",
    )
    assert result["ok"] is False
    text = result["answer"].lower()
    assert "450" in text
    assert (
        "registry" in text
        or "not a valid" in text
        or "does not exist" in text
        or "authoritative" in text
    )
    # Softened: must not claim 125 always applies to every contravention.
    assert "do not assume" in text
    # Invented explanation of invalid section must not be retained.
    assert "deals with the penalties for" not in text
    assert "imposes a general penalty like section 125" not in text


def test_rule_36_37_not_routed_as_calculation():
    q = (
        "What are ITC conditions including Section 16, Rule 36/37, "
        "Section 17(5) and GSTR-2B?"
    )
    assert classify_query(q, use_llm=False) == "professional"


def test_prefer_firm_documents_routes_firm():
    q = (
        "Expense discrepancy procedures. Prefer firm documents and cite "
        "pages only when relevant."
    )
    assert classify_query(q, use_llm=False) == "firm_documents"


# --- Q8 GST calculation ---


def test_q8_gst_calculation_and_assumptions():
    details = try_calculate("Calculate GST at 18% on 50000")
    assert details is not None
    assert details["ok"] is True
    assert details["result"] == "9000.00"
    formatted = format_calculation_answer(details)
    assert "intra-state" in formatted.lower() or "cgst" in formatted.lower()
    assert "inter-state" in formatted.lower() or "igst" in formatted.lower()
    assert "formula" in formatted.lower()
    assert details.get("answer_source") == "calculated"


# --- Q10 Hinglish ---


def test_q10_hinglish_gst_checklist_and_routing():
    q = "GST ITC claim karne se pehle kaunse red flags check karna chahiye?"
    # professional via GST/ITC terms
    assert classify_query(q, use_llm=False) in {"professional", "general_knowledge"}
    addon = checklist_prompt_addon(q, enabled=True)
    # Either ITC or hinglish checklist should fire
    assert addon
    assert "2B" in addon or "red-flag" in addon.lower() or "violation" in addon.lower()


# --- Source label missing ---


def test_missing_source_label_hint_flagged():
    issues = completeness_issues(
        "Just some advice without a banner.",
        question="recommendations",
        source_label="general_knowledge",
        firm_claims_supported=False,
    )
    assert "missing_gk_label_hint" in issues


def test_firm_answer_drops_irrelevant_cites_and_not_false_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "- Expense vouchers needed (Guidance Note_Audit of Banks_2026.pdf, p.829)\n"
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = True
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        result = answer_firm_documents(
            "Explain accounting expense discrepancy procedures.",
            [
                _hit(
                    text="Press conference remarks about monetary policy stance."
                )
            ],
        )
    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"
