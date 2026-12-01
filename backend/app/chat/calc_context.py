"""Safe multi-turn calculation context binding (P3-E).

Reuses only explicitly established inputs from a prior successful calculation.
Never invents rates, amounts, periods, or cross-type values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.chat.calc import try_calculate

_NUM_NAMED = r"(?P<num>\d+(?:,\d{2,3})*(?:\.\d+)?)"


def _parse_num(raw: str) -> str:
    """Strip grouping commas; keep digits/decimal for calc handlers."""
    return (raw or "").replace(",", "").strip()


def _num_after(pattern_prefix: str, text: str) -> str | None:
    """Return first numeric token after a cue prefix match."""
    m = re.search(pattern_prefix + r"\s*(?:rs\.?|₹)?\s*" + _NUM_NAMED, text, re.I)
    if not m:
        return None
    return _parse_num(m.group("num"))


# Presence detection for override follow-ups.
_AMOUNT_OVERRIDE_RE = re.compile(
    r"(?:what\s+if|agar|if)\s+(?:the\s+)?(?:amount|base|principal|loan|sum|रकम|राशि)"
    r"|(?:amount|base|principal|loan|रकम|राशि)\s+(?:rs\.?|₹)?\s*\d"
    r"|अगर\s+(?:रकम|राशि)",
    re.I,
)
_RATE_OVERRIDE_RE = re.compile(
    r"(?:what\s+if|agar|if)\s+(?:the\s+)?(?:rate|gst\s*rate|interest\s*rate)"
    r"|(?:rate|दर)\s*(?:is|=|:|ho|हो|kar|कर)?\s*(?:do|दो)?\s*\d"
    r"|इसमें\s+rate\s*\d"
    r"|agar\s+rate\s*\d",
    re.I,
)
_PERIOD_OVERRIDE_RE = re.compile(
    r"(?:what\s+if|agar|if)\s+(?:the\s+)?(?:period|time|duration|tenure|years?|months?)"
    r"|(?:period|time|duration|tenure)\s+\d"
    r"|ab\s+period\s+\d"
    r"|\d+\s*(?:years?|months?)",
    re.I,
)

_TYPE_EMI_RE = re.compile(r"\bemi\b", re.I)
_TYPE_GST_RE = re.compile(r"\bgst\b|\btax\s+at\b", re.I)
_TYPE_SI_RE = re.compile(r"simple\s+interest|\bSI\b", re.I)
_TYPE_CI_RE = re.compile(r"compound\s+interest", re.I)
_TYPE_TDS_RE = re.compile(r"\btds\b", re.I)

# Vague reference without a concrete override — must not execute.
_VAGUE_AMOUNT_RE = re.compile(
    r"\b(that|the|us|usi|woh|yeh)\s+(amount|sum|figure|value|रकम)\b"
    r"|\bwhat\s+about\s+(that|the)\s+amount\b",
    re.I,
)


@dataclass(frozen=True)
class CalculationContext:
    """Explicitly established inputs from a prior successful calculation."""

    calc_type: str
    values: dict[str, str] = field(default_factory=dict)
    source_question: str | None = None
    provenance: str = "history_user"


def _infer_calc_type(result: dict, question: str) -> str | None:
    formula = (result.get("formula") or "").lower()
    inputs = result.get("inputs") or {}
    q = question or ""
    if "gst" in formula or (
        _TYPE_GST_RE.search(q) and "base" in inputs and "rate_percent" in inputs
    ):
        return "gst"
    if "emi" in formula or "annual_rate_percent" in inputs:
        return "emi"
    if formula.startswith("si ") or "si =" in formula:
        return "simple_interest"
    if "ci =" in formula or "compound" in formula:
        return "compound_interest"
    if "tds" in formula:
        return "tds"
    if "percent" in inputs and "base" in inputs and "gst" not in formula:
        return "percentage_of"
    if _TYPE_EMI_RE.search(q) and "principal" in inputs:
        return "emi"
    if _TYPE_SI_RE.search(q) and "principal" in inputs and "time_years" in inputs:
        return "simple_interest"
    if _TYPE_CI_RE.search(q):
        return "compound_interest"
    if _TYPE_TDS_RE.search(q):
        return "tds"
    if _TYPE_GST_RE.search(q) and "rate_percent" in inputs and "base" in inputs:
        return "gst"
    return None


def context_from_calculation_result(
    result: dict,
    *,
    source_question: str | None = None,
    provenance: str = "history_user",
) -> CalculationContext | None:
    if not result or not result.get("ok"):
        return None
    calc_type = _infer_calc_type(result, source_question or "")
    if not calc_type:
        return None
    values = {k: str(v) for k, v in (result.get("inputs") or {}).items()}
    if not values:
        return None
    return CalculationContext(
        calc_type=calc_type,
        values=values,
        source_question=source_question,
        provenance=provenance,
    )


def extract_calculation_context(
    history: list[dict] | None,
) -> CalculationContext | None:
    """Walk recent user turns newest-first; keep the latest successful calc."""
    if not history:
        return None
    for item in reversed(history):
        role = (item.get("role") or "").strip().lower()
        content = (item.get("content") or "").strip()
        if role != "user" or not content:
            continue
        result = try_calculate(content)
        ctx = context_from_calculation_result(
            result or {},
            source_question=content,
            provenance="history_user",
        )
        if ctx is not None:
            return ctx
    return None


def _requested_calc_type(question: str, prior: CalculationContext | None) -> str | None:
    q = question or ""
    if _TYPE_EMI_RE.search(q):
        return "emi"
    if _TYPE_CI_RE.search(q):
        return "compound_interest"
    if _TYPE_SI_RE.search(q):
        return "simple_interest"
    if _TYPE_TDS_RE.search(q):
        return "tds"
    if _TYPE_GST_RE.search(q):
        return "gst"
    if prior and has_calc_override_cues(q):
        return prior.calc_type
    return None


def has_calc_override_cues(question: str) -> bool:
    q = question or ""
    if _VAGUE_AMOUNT_RE.search(q) and not (
        _AMOUNT_OVERRIDE_RE.search(q)
        or _RATE_OVERRIDE_RE.search(q)
        or _PERIOD_OVERRIDE_RE.search(q)
    ):
        return False
    return bool(
        _AMOUNT_OVERRIDE_RE.search(q)
        or _RATE_OVERRIDE_RE.search(q)
        or _PERIOD_OVERRIDE_RE.search(q)
    )


def extract_overrides(question: str) -> dict[str, str]:
    """Field overrides explicitly present in the current question."""
    q = question or ""
    out: dict[str, str] = {}

    amount = (
        _num_after(
            r"(?:what\s+if|agar|if)\s+(?:the\s+)?"
            r"(?:amount|base|principal|loan|sum|रकम|राशि)\s+(?:is|be|=|ho|हो)",
            q,
        )
        or _num_after(
            r"(?:amount|base|principal|loan|रकम|राशि)",
            q,
        )
        or _num_after(r"अगर\s+(?:रकम|राशि)", q)
    )
    if amount:
        out["amount"] = amount

    rate = (
        _num_after(
            r"(?:what\s+if|agar|if)\s+(?:the\s+)?"
            r"(?:rate|gst\s*rate|interest\s*rate)\s+(?:is|be|=|ho|हो)",
            q,
        )
        or _num_after(r"इसमें\s+rate", q)
        or _num_after(r"agar\s+rate", q)
        or _num_after(r"(?:rate|दर)\s*(?:is|=|:|ho|हो|kar|कर)?\s*(?:do|दो)?", q)
    )
    if rate:
        out["rate"] = rate

    period = (
        _num_after(
            r"(?:what\s+if|agar|if)\s+(?:the\s+)?"
            r"(?:period|time|duration|tenure|years?|months?)\s+(?:is|be|=|ho|हो)",
            q,
        )
        or _num_after(r"ab\s+period", q)
        or _num_after(r"(?:period|time|duration|tenure)", q)
    )
    if not period:
        m = re.search(r"(?P<num>\d+(?:,\d{2,3})*(?:\.\d+)?)\s*(?:years?|months?)", q, re.I)
        if m:
            period = _parse_num(m.group("num"))
    if period:
        if re.search(r"month", q, re.I):
            out["months"] = period
        else:
            out["time_years"] = period
    return out


_REQUIRED: dict[str, tuple[str, ...]] = {
    "gst": ("base", "rate_percent"),
    "simple_interest": ("principal", "rate_percent", "time_years"),
    "compound_interest": ("principal", "rate_percent", "time_years"),
    "emi": ("principal", "annual_rate_percent", "months"),
    "tds": ("amount", "rate_percent"),
    "percentage_of": ("percent", "base"),
}


def _merge_values(
    calc_type: str,
    prior: CalculationContext,
    overrides: dict[str, str],
) -> dict[str, str] | None:
    """Merge prior values with current overrides. None if required missing."""
    values = dict(prior.values)
    if calc_type == "gst":
        if "amount" in overrides:
            values["base"] = overrides["amount"]
        if "rate" in overrides:
            values["rate_percent"] = overrides["rate"]
    elif calc_type in {"simple_interest", "compound_interest"}:
        if "amount" in overrides:
            values["principal"] = overrides["amount"]
        if "rate" in overrides:
            values["rate_percent"] = overrides["rate"]
        if "time_years" in overrides:
            values["time_years"] = overrides["time_years"]
    elif calc_type == "emi":
        if "amount" in overrides:
            values["principal"] = overrides["amount"]
        if "rate" in overrides:
            values["annual_rate_percent"] = overrides["rate"]
        if "months" in overrides:
            values["months"] = overrides["months"]
        elif "time_years" in overrides:
            try:
                values["months"] = str(int(float(overrides["time_years"]) * 12))
            except ValueError:
                return None
    elif calc_type == "tds":
        if "amount" in overrides:
            values["amount"] = overrides["amount"]
        if "rate" in overrides:
            values["rate_percent"] = overrides["rate"]
    elif calc_type == "percentage_of":
        if "amount" in overrides:
            values["base"] = overrides["amount"]
        if "rate" in overrides:
            values["percent"] = overrides["rate"]
    else:
        return None

    required = _REQUIRED.get(calc_type, ())
    if any(not values.get(k) for k in required):
        return None
    return values


def _synthesize_question(calc_type: str, values: dict[str, str]) -> str | None:
    try:
        if calc_type == "gst":
            return f"Calculate GST at {values['rate_percent']}% on {values['base']}"
        if calc_type == "simple_interest":
            return (
                f"simple interest on {values['principal']} at "
                f"{values['rate_percent']}% for {values['time_years']} years"
            )
        if calc_type == "compound_interest":
            return (
                f"compound interest on {values['principal']} at "
                f"{values['rate_percent']}% for {values['time_years']}"
            )
        if calc_type == "emi":
            return (
                f"EMI principal {values['principal']} rate "
                f"{values['annual_rate_percent']}% tenure months {values['months']}"
            )
        if calc_type == "tds":
            return f"TDS at {values['rate_percent']}% on {values['amount']}"
        if calc_type == "percentage_of":
            return f"{values['percent']}% of {values['base']}"
    except KeyError:
        return None
    return None


def try_contextual_calculate(
    question: str,
    history: list[dict] | None,
    *,
    preferred_handler_names: list[str] | None = None,
) -> dict | None:
    """Attempt a deterministic calc using prior context + current overrides.

    Returns a try_calculate-compatible result, or None when binding is unsafe.
    Does not invent missing required inputs.
    """
    cleaned = (question or "").strip()
    if not cleaned:
        return None

    # Direct calculable current question wins — caller should use try_calculate.
    direct = try_calculate(
        cleaned, preferred_handler_names=preferred_handler_names
    )
    if direct is not None and direct.get("ok"):
        return None

    # Vague "that amount" without numeric override → do not execute.
    if _VAGUE_AMOUNT_RE.search(cleaned) and not has_calc_override_cues(cleaned):
        return None

    prior = extract_calculation_context(history)
    if prior is None:
        return None

    requested = _requested_calc_type(cleaned, prior)
    if requested is None:
        return None
    # Never carry GST rate into EMI (or any cross-type bind).
    if requested != prior.calc_type:
        return None

    overrides = extract_overrides(cleaned)
    if not overrides:
        return None

    merged = _merge_values(requested, prior, overrides)
    if merged is None:
        return None

    synthetic = _synthesize_question(requested, merged)
    if not synthetic:
        return None

    result = try_calculate(
        synthetic, preferred_handler_names=preferred_handler_names
    )
    if not result or not result.get("ok"):
        return None

    reused = [
        k
        for k in _REQUIRED.get(requested, ())
        if k in prior.values and str(merged.get(k)) == str(prior.values.get(k))
    ]
    replaced = [
        k for k, v in merged.items() if str(prior.values.get(k, "")) != str(v)
    ]
    assumptions = list(result.get("assumptions") or [])
    if reused:
        assumptions.append("Reused prior calculation inputs: " + ", ".join(reused))
    if replaced:
        assumptions.append(
            "Overridden from current question: " + ", ".join(sorted(replaced))
        )
    return {
        **result,
        "assumptions": assumptions,
        "calc_type": requested,
        "context_bound": True,
        "context_source_question": prior.source_question,
        "synthetic_question": synthetic,
        # Preserve original user question for answer generation / logging.
        "original_question": cleaned,
    }
