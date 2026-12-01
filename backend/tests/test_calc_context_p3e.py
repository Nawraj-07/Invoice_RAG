"""P3-E: safe multi-turn calculation context binding (offline, no OpenAI)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.chat.calc import try_calculate
from app.chat.calc_context import (
    CalculationContext,
    extract_calculation_context,
    extract_overrides,
    has_calc_override_cues,
    try_contextual_calculate,
)
from app.chat.orchestrate import answer_question
from app.core.config import settings


GST_HIST = [
    {"role": "user", "content": "Calculate GST at 18% on 50000"},
    {"role": "assistant", "content": "GST = 9000.00 on base 50000 at 18%."},
]

SI_HIST = [
    {
        "role": "user",
        "content": "simple interest on 100000 at 10% for 2 years",
    },
    {"role": "assistant", "content": "SI = 20000.00"},
]

GST_NO_RATE_HIST = [
    {"role": "user", "content": "Calculate GST on 50000"},
    {"role": "assistant", "content": "Please provide the GST rate."},
]


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    monkeypatch.setattr(settings, "DOMAIN_INTELLIGENCE_ENABLED", False)
    monkeypatch.setattr(settings, "CLARIFICATION_ENABLED", False)


# ---------------------------------------------------------------------------
# Unit: extraction / binding
# ---------------------------------------------------------------------------


def test_extract_context_from_gst_history():
    ctx = extract_calculation_context(GST_HIST)
    assert ctx is not None
    assert ctx.calc_type == "gst"
    assert ctx.values["base"] == "50000"
    assert ctx.values["rate_percent"] == "18"
    assert ctx.provenance == "history_user"


def test_extract_context_no_history():
    assert extract_calculation_context(None) is None
    assert extract_calculation_context([]) is None


def test_example_a_reuse_rate_override_amount():
    r = try_contextual_calculate(
        "What if the amount is 75000 instead?", GST_HIST
    )
    assert r is not None
    assert r["ok"] is True
    assert r["context_bound"] is True
    assert r["inputs"]["base"] == "75000"
    assert r["inputs"]["rate_percent"] == "18"
    assert r["result"] == "13500.00"


def test_example_b_reuse_amount_override_rate():
    r = try_contextual_calculate(
        "What if the rate is 12% instead?", GST_HIST
    )
    assert r is not None
    assert r["inputs"]["base"] == "50000"
    assert r["inputs"]["rate_percent"] == "12"
    assert r["result"] == "6000.00"


def test_example_c_reuse_principal_rate_override_period():
    r = try_contextual_calculate("What if the period is 3 years?", SI_HIST)
    assert r is not None
    assert r["inputs"]["principal"] == "100000"
    assert r["inputs"]["rate_percent"] == "10"
    assert r["inputs"]["time_years"] == "3"
    assert r["result"] == "30000.00"


def test_example_d_missing_rate_not_invented():
    r = try_contextual_calculate(
        "What if the amount is 75000?", GST_NO_RATE_HIST
    )
    assert r is None
    assert extract_calculation_context(GST_NO_RATE_HIST) is None


def test_example_e_gst_rate_not_carried_into_emi():
    # Incomplete EMI must not bind GST rate.
    r = try_contextual_calculate("Calculate EMI on 1000000", GST_HIST)
    assert r is None
    direct = try_calculate("Calculate EMI on 1000000")
    assert direct is None


def test_example_f_ambiguous_amount_reference_no_execute():
    assert has_calc_override_cues("What about that amount?") is False
    assert try_contextual_calculate("What about that amount?", GST_HIST) is None


@pytest.mark.parametrize(
    "question,expected_amount,expected_rate",
    [
        ("Amount 75000 kar dein toh?", "75000", "18"),
        ("Agar rate 12% ho toh?", "50000", "12"),
        ("अगर रकम 75,000 हो तो?", "75000", "18"),
        ("इसमें rate 12% कर दो।", "50000", "12"),
    ],
)
def test_multilingual_gst_overrides(question, expected_amount, expected_rate):
    r = try_contextual_calculate(question, GST_HIST)
    assert r is not None
    assert r["inputs"]["base"] == expected_amount
    assert r["inputs"]["rate_percent"] == expected_rate


def test_hinglish_period_override_si():
    r = try_contextual_calculate("Ab period 3 years kar do.", SI_HIST)
    assert r is not None
    assert r["inputs"]["time_years"] == "3"
    assert r["result"] == "30000.00"


def test_current_overrides_prior_values():
    ov = extract_overrides("What if the amount is 75000 instead?")
    assert ov == {"amount": "75000"}
    ov = extract_overrides("What if the rate is 12% instead?")
    assert ov == {"rate": "12"}


def test_direct_full_question_does_not_bind():
    """Complete current calc wins; contextual returns None so caller uses direct."""
    r = try_contextual_calculate(
        "Calculate GST at 5% on 1000", GST_HIST
    )
    assert r is None
    direct = try_calculate("Calculate GST at 5% on 1000")
    assert direct is not None and direct["result"] == "50.00"


def test_existing_calc_without_context_unchanged():
    result = try_calculate("Calculate GST at 18% on 50000")
    assert result is not None
    assert result["result"] == "9000.00"
    assert "context_bound" not in result


def test_calculation_context_schema_fields():
    ctx = CalculationContext(
        calc_type="gst",
        values={"base": "50000", "rate_percent": "18"},
        source_question="Calculate GST at 18% on 50000",
        provenance="history_user",
    )
    assert set(ctx.values) == {"base", "rate_percent"}
    assert ctx.calc_type == "gst"


# ---------------------------------------------------------------------------
# Orchestration: no retrieval / no LLM for bound calcs
# ---------------------------------------------------------------------------


def test_orchestrate_example_a_no_retrieval(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks, patch(
        "app.chat.orchestrate.answer_professional"
    ) as answer_professional, patch(
        "app.chat.orchestrate.web_search"
    ) as web_search:
        result = answer_question(
            "What if the amount is 75000 instead?",
            history=GST_HIST,
            debug=True,
        )

    search_chunks.assert_not_called()
    answer_professional.assert_not_called()
    web_search.assert_not_called()
    assert result["answer_source"] == "calculated"
    assert result["retrieval_skipped"] is True
    assert result["calculation_details"]["result"] == "13500.00"
    assert result["calculation_details"]["context_bound"] is True
    assert result["usage"]["llm_calls"] == 0
    assert result["usage"]["embed_calls"] == 0
    assert result["debug"]["original_query"] == (
        "What if the amount is 75000 instead?"
    )


def test_orchestrate_example_d_does_not_invent_rate(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "need rate",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "low",
            "warnings": [],
        },
    ) as answer_professional, patch(
        "app.chat.orchestrate.search_chunks"
    ) as search_chunks:
        result = answer_question(
            "What if the amount is 75000?",
            history=GST_NO_RATE_HIST,
        )

    search_chunks.assert_not_called()
    answer_professional.assert_called_once()
    assert result["answer_source"] != "calculated"
    assert result.get("calculation_details") in (None, {})


def test_orchestrate_example_e_emi_isolation(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="calculation"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "need EMI inputs",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "low",
            "warnings": [],
        },
    ), patch("app.chat.orchestrate.search_chunks") as search_chunks:
        result = answer_question(
            "Calculate EMI on 1000000",
            history=GST_HIST,
        )

    search_chunks.assert_not_called()
    assert result["answer_source"] != "calculated"
    details = result.get("calculation_details")
    assert not details or not details.get("ok")


def test_orchestrate_example_f_ambiguous_no_calc(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "clarify",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "low",
            "warnings": [],
        },
    ) as answer_professional, patch(
        "app.chat.orchestrate.search_chunks"
    ) as search_chunks:
        result = answer_question(
            "What about that amount?",
            history=GST_HIST,
        )

    search_chunks.assert_not_called()
    answer_professional.assert_called_once()
    assert result["answer_source"] != "calculated"


def test_orchestrate_no_history_override_does_not_calc(offline):
    with patch(
        "app.chat.orchestrate.classify_query", return_value="professional"
    ), patch(
        "app.chat.orchestrate.answer_professional",
        return_value={
            "answer": "clarify",
            "grounded": False,
            "model": "mock",
            "sources": [],
            "web_sources": [],
            "answer_type": "professional",
            "answer_source": "professional",
            "confidence": "low",
            "warnings": [],
        },
    ), patch("app.chat.orchestrate.search_chunks") as search_chunks:
        result = answer_question("What if the amount is 75000 instead?")

    search_chunks.assert_not_called()
    assert result["answer_source"] != "calculated"


def test_orchestrate_baseline_gst_still_deterministic(offline):
    with patch("app.chat.orchestrate.search_chunks") as search_chunks:
        result = answer_question("Calculate GST at 18% on 10000")

    search_chunks.assert_not_called()
    assert result["answer_source"] == "calculated"
    assert result["calculation_details"]["result"] == "1800.00"
    assert not result["calculation_details"].get("context_bound")
