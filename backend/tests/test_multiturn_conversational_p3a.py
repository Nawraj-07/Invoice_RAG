"""P3-A/P3-B: offline multi-turn conversational evaluation suite.

P3-A locked the scenarios; P3-B antecedent selection makes the former
strict xfails pass without weakening expectations.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from app.chat.calc import try_calculate
from app.chat.followup import looks_like_followup, rewrite_followup_for_retrieval
from app.chat.language import detect_language, translate_query_to_english
from app.core.config import settings
from app.evaluation.dataset_loader import load_dataset


@pytest.fixture
def deterministic_rewrite(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")


def _rw(question: str, history: list[dict] | None) -> str:
    return rewrite_followup_for_retrieval(question, history)


# --- Fixtures loadability ----------------------------------------------------


def test_conversational_dataset_loads_p3a_cases():
    cases = load_dataset("conversational")
    ids = {c.id for c in cases}
    assert "conv_p3a_older_topic_180day" in ids
    assert "conv_p3a_assistant_antecedent_threshold" in ids
    assert "conv_p3a_related_independent_gstr3b" in ids
    assert len(cases) >= 16


def test_conversational_cases_json_count_matches_cases():
    path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "evaluation"
        / "datasets"
        / "conversational_cases.json"
    )
    import json

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["count"] == len(raw["cases"])
    assert raw["version"].startswith("opt_v2")


# --- 1. Older topic reference ------------------------------------------------


ITC_THEN_EMI = [
    {"role": "user", "content": "Explain ITC under Section 16."},
    {
        "role": "assistant",
        "content": (
            "ITC under Section 16 requires a valid tax invoice and the "
            "180-day payment rule under Rule 37."
        ),
    },
    {"role": "user", "content": "Show me the EMI calculation formula."},
    {
        "role": "assistant",
        "content": "EMI = P*r*(1+r)^n / ((1+r)^n-1) for principal P, rate r, tenure n.",
    },
]


def test_older_topic_180day_should_bind_itc_not_emi(deterministic_rewrite):
    q = "What about the 180-day rule again?"
    assert looks_like_followup(q, ITC_THEN_EMI) is True
    rewritten = _rw(q, ITC_THEN_EMI)
    # P3-B: retrieval context from older ITC turn, not EMI.
    assert "EMI" not in rewritten
    assert any(tok in rewritten for tok in ("ITC", "Section 16", "Rule 37"))
    assert "180" in rewritten
    assert "follow-up" in rewritten


# --- 2. Assistant-side antecedent --------------------------------------------


TAX_AUDIT_ASSISTANT = [
    {"role": "user", "content": "When is tax audit applicable?"},
    {
        "role": "assistant",
        "content": (
            "Tax audit under Section 44AB applies above turnover thresholds of "
            "Rs 1 crore / 10 crore depending on cash receipts."
        ),
    },
]


def test_assistant_antecedent_threshold_should_resolve(deterministic_rewrite):
    q = "What was the threshold you mentioned?"
    assert looks_like_followup(q, TAX_AUDIT_ASSISTANT) is True
    rewritten = _rw(q, TAX_AUDIT_ASSISTANT)
    assert any(
        tok in rewritten.lower()
        for tok in ("1 crore", "44ab", "threshold", "tax audit")
    )
    assert "follow-up" in rewritten


# --- 3. Explicit topic return ------------------------------------------------


ITC_THEN_EMI_SHORT = [
    {"role": "user", "content": "Explain ITC under Section 16."},
    {"role": "assistant", "content": "Section 16 sets ITC eligibility conditions."},
    {"role": "user", "content": "Explain EMI."},
    {"role": "assistant", "content": "EMI is the equated monthly installment formula."},
]


def test_explicit_topic_return_should_anchor_itc(deterministic_rewrite):
    q = "Going back to my earlier ITC question, explain blocked credits."
    assert looks_like_followup(q, ITC_THEN_EMI_SHORT) is True
    rewritten = _rw(q, ITC_THEN_EMI_SHORT)
    assert "EMI" not in rewritten
    assert "Section 16" in rewritten or "ITC" in rewritten
    assert "blocked" in rewritten.lower()


# --- 4. Related but independent ----------------------------------------------


def test_related_independent_gstr3b_not_followup(deterministic_rewrite):
    hist = [
        {"role": "user", "content": "Explain ITC under Section 16."},
        {"role": "assistant", "content": "Section 16 ITC conditions summarized."},
    ]
    q = "What is the GSTR-3B due date?"
    assert looks_like_followup(q, hist) is False
    assert _rw(q, hist) == q


# --- 5. Ambiguous legal reference --------------------------------------------


def test_ambiguous_section16_empty_history_no_invented_antecedent(
    deterministic_rewrite,
):
    q = "Section 16?"
    assert looks_like_followup(q, []) is False
    assert _rw(q, []) == q


def test_ambiguous_section16_after_gst_documents_current_rewrite(
    deterministic_rewrite,
):
    hist = [
        {"role": "user", "content": "Explain GST ITC under CGST Section 16."},
        {"role": "assistant", "content": "CGST Section 16 lists ITC eligibility."},
    ]
    q = "Section 16?"
    # CURRENT: treated as follow-up to GST prior (plausible but still ambiguous).
    assert looks_like_followup(q, hist) is True
    rewritten = _rw(q, hist)
    assert "CGST Section 16" in rewritten or "Section 16" in rewritten


def test_ambiguous_section16_after_form16_must_not_assume_form16(
    deterministic_rewrite,
):
    hist = [
        {"role": "user", "content": "How do I download Form 16 for TDS?"},
        {"role": "assistant", "content": "Form 16 is available from TRACES."},
    ]
    q = "Section 16?"
    rewritten = _rw(q, hist)
    # P3-B: leave original query — do not bind Form 16 / TRACES.
    assert rewritten == q
    assert "Form 16" not in rewritten
    assert "TRACES" not in rewritten


# --- 6. Numeric / legal-reference preservation -------------------------------


def test_rewrite_preserves_legal_and_numeric_references(deterministic_rewrite):
    hist = [
        {
            "role": "user",
            "content": (
                "Explain tax audit under Section 44AB and Rule 37, "
                "180 days, GSTR-2B at 18%."
            ),
        },
        {"role": "assistant", "content": "Summarized those references."},
    ]
    cases = [
        ("What about Rule 37?", ("Rule 37", "44AB")),
        ("Aur 180 days rule kya hai?", ("180", "44AB")),
        ("What about GSTR-2B?", ("GSTR-2B", "44AB")),
        ("What if rate is 18%?", ("18%", "44AB")),
    ]
    for q, must_have in cases:
        rewritten = _rw(q, hist)
        assert looks_like_followup(q, hist) is True, q
        for token in must_have:
            assert token in rewritten, f"{token!r} missing in {rewritten!r}"
        # Current question tokens also retained.
        assert q.split()[0] in rewritten or "follow-up" in rewritten


# --- 7. Multilingual follow-ups ----------------------------------------------


GST_ITC_HIST = [
    {"role": "user", "content": "Explain GST ITC claim conditions."},
    {"role": "assistant", "content": "Invoice aur supplier compliance check karein."},
]


def test_multilingual_followups_detected(deterministic_rewrite):
    followups = [
        "Uske baare mein aur batao.",
        "Aur 180 days rule kya hai?",
        "उस limit की calculation कैसे होगी?",
    ]
    for q in followups:
        assert looks_like_followup(q, GST_ITC_HIST) is True, q
        rewritten = _rw(q, GST_ITC_HIST)
        assert "GST ITC" in rewritten or "follow-up" in rewritten
        # Technical English fragments in the follow-up must survive.
        if "180" in q:
            assert "180" in rewritten
        if "limit" in q.lower():
            assert "limit" in rewritten.lower()
        if "calculation" in q.lower() or "calculation" in q:
            assert "calculation" in rewritten.lower()


def test_section139_mixed_language_is_self_contained(deterministic_rewrite):
    """English statute inside Hinglish — independent when no matching prior."""
    q = "Section 139 ke under kya provision hai?"
    assert looks_like_followup(q, GST_ITC_HIST) is False
    assert _rw(q, GST_ITC_HIST) == q
    assert "Section 139" in q


def test_hindi_with_english_tax_terms_preserved_on_followup(deterministic_rewrite):
    hist = [
        {
            "role": "user",
            "content": "GST Section 16 ITC aur GSTR-2B ke baare mein batao.",
        },
        {"role": "assistant", "content": "ITC and GSTR-2B overview."},
    ]
    q = "Aur GSTR-2B reconcile kaise kare under Section 16?"
    rewritten = _rw(q, hist)
    assert looks_like_followup(q, hist) is True
    assert "GSTR-2B" in rewritten
    assert "Section 16" in rewritten


# --- 8. Translation and rewrite interaction ----------------------------------


def test_translate_then_rewrite_keeps_english_technical_terms(deterministic_rewrite):
    hist = [
        {"role": "user", "content": "GST ITC claim conditions batao."},
        {"role": "assistant", "content": "ITC conditions summarized."},
    ]
    q = "Aur GSTR-2B reconcile kaise kare for Rule 37?"
    assert detect_language(q) in {"hinglish", "hi", "en"}

    # Offline: translate without API returns original (no OpenAI).
    with patch.object(settings, "OPENAI_API_KEY", ""):
        translated = translate_query_to_english(q)
    assert translated == q
    assert "GSTR-2B" in translated
    assert "Rule 37" in translated

    # Orchestrate overwrites embed_query with rewrite when follow-up fires.
    rewritten = _rw(q, hist)
    assert rewritten != q
    for token in ("GSTR-2B", "Rule 37"):
        assert token in rewritten


# --- 9. No-context behavior --------------------------------------------------


@pytest.mark.parametrize(
    "q",
    [
        "What about it?",
        "Uske baare mein batao.",
        "और इसके बारे में?",
    ],
)
def test_no_context_does_not_invent_antecedent(deterministic_rewrite, q):
    assert looks_like_followup(q, []) is False
    assert looks_like_followup(q, None) is False
    assert _rw(q, []) == q
    assert _rw(q, None) == q


# --- 10. Calculation context -------------------------------------------------


CALC_HIST = [
    {"role": "user", "content": "Calculate GST at 18% on 50000"},
    {"role": "assistant", "content": "GST at 18% on 50000 is 9000."},
]


def test_calc_followup_rewrite_exposes_prior_rate_and_base(deterministic_rewrite):
    q = "What if the amount is 75000 instead?"
    assert looks_like_followup(q, CALC_HIST) is True
    rewritten = _rw(q, CALC_HIST)
    assert "18%" in rewritten or "18" in rewritten
    assert "50000" in rewritten
    assert "75000" in rewritten


def test_calc_followup_does_not_invent_values_in_calculator():
    """Incomplete follow-up alone must not invent 18%/50000."""
    q = "What if the amount is 75000 instead?"
    result = try_calculate(q)
    assert result is None or not result.get("ok")
    if result and result.get("inputs"):
        # If a parser returns something, it must not invent the prior rate.
        assert str(result["inputs"].get("rate_percent", "")) not in {"18", "18.0"}


def test_calc_complete_question_still_computes_without_history():
    result = try_calculate("Calculate GST at 18% on 75000")
    assert result is not None and result.get("ok")
    assert "13500" in str(result.get("result") or "")
