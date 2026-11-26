"""Deterministic financial / math calculations (no eval)."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_NUM = r"(-?\d+(?:\.\d+)?)"


def try_calculate(
    question: str,
    *,
    preferred_handler_names: list[str] | None = None,
) -> dict | None:
    """Parse a calculation request. Return details or None if not calculable.

    ``preferred_handler_names`` may reorder allowlisted pack handlers first;
    all existing handlers remain available as fallback. Formulas unchanged.
    """
    text = (question or "").strip()
    if not text:
        return None

    handlers = (
        _gst,
        _percentage_of,
        _simple_interest,
        _compound_interest,
        _emi,
        _tds_flat,
        _gross_net_profit,
        _working_capital,
        _ratio,
        _percentage_change,
        _sum_chain,
        _add_subtract_multiply_divide,
    )
    if preferred_handler_names:
        from app.domain_intelligence.calc_handlers import filter_handlers_by_names

        handlers = filter_handlers_by_names(handlers, preferred_handler_names)
    for handler in handlers:
        result = handler(text)
        if result is not None:
            return result
    return None


def _d(value: str | float | Decimal) -> Decimal:
    return Decimal(str(value))


def _money(value: Decimal, places: str = "0.01") -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _ok(
    *,
    result: Decimal,
    formula: str,
    inputs: dict,
    steps: list[str],
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
) -> dict:
    return {
        "ok": True,
        "result": str(_money(result) if abs(result) < Decimal("1e12") else result),
        "result_raw": str(result),
        "formula": formula,
        "inputs": {k: str(v) for k, v in inputs.items()},
        "steps": steps,
        "assumptions": assumptions or [],
        "warnings": warnings or [],
        "answer_source": "calculated",
    }


def _fail(message: str, **extra) -> dict:
    return {
        "ok": False,
        "error": message,
        "answer_source": "calculated",
        **extra,
    }


def _gst(text: str) -> dict | None:
    # GST at 18% on 10000 / calculate GST 18% of 5000
    m = re.search(
        rf"(?:gst|tax)\s*(?:at|@)?\s*{_NUM}\s*%?\s*(?:on|of)\s*(?:rs\.?\s*)?{_NUM}",
        text,
        re.I,
    )
    if not m:
        m = re.search(
            rf"(?:calculate|compute)?\s*gst\s*{_NUM}\s*%\s*(?:of|on)\s*(?:rs\.?\s*)?{_NUM}",
            text,
            re.I,
        )
    if not m:
        return None
    rate, base = _d(m.group(1)), _d(m.group(2))
    if rate < 0 or base < 0:
        return _fail("GST rate and base must be non-negative.", inputs={"rate": rate, "base": base})
    gst = _money(base * rate / Decimal(100))
    total = _money(base + gst)
    half = _money(gst / Decimal(2)) if rate == Decimal("18") else None
    steps = [
        f"Base = {base}",
        f"Rate = {rate}%",
        f"GST = {base} × {rate} / 100 = {gst}",
        f"Invoice total (base + GST) = {total}",
    ]
    if half is not None:
        steps.append(
            f"If intra-state at {rate}%: CGST {half} + SGST {half}; "
            f"if inter-state: IGST {gst}"
        )
    return _ok(
        result=gst,
        formula="GST = base × rate / 100; Total = base + GST",
        inputs={"base": base, "rate_percent": rate},
        steps=steps,
        assumptions=[
            "Rate applied as a flat percentage on the given base.",
            "Intra-state → CGST+SGST split of the GST amount; "
            "inter-state → IGST equal to the GST amount "
            "(place of supply not verified).",
        ],
        warnings=[],
    )


def _percentage_of(text: str) -> dict | None:
    m = re.search(rf"{_NUM}\s*%\s*of\s*{_NUM}", text, re.I)
    if not m:
        return None
    pct, base = _d(m.group(1)), _d(m.group(2))
    value = _money(base * pct / Decimal(100))
    return _ok(
        result=value,
        formula="value = base × percent / 100",
        inputs={"percent": pct, "base": base},
        steps=[f"{pct}% of {base} = {value}"],
    )


def _simple_interest(text: str) -> dict | None:
    if not re.search(r"simple\s+interest|\bSI\b", text, re.I):
        # also: interest on P at R% for T years (simple unless compound said)
        if not re.search(r"\binterest\b", text, re.I):
            return None
        if re.search(r"compound", text, re.I):
            return None
    m = re.search(
        rf"(?:principal|p)\s*[:=]?\s*{_NUM}.*?(?:rate|r)\s*[:=]?\s*{_NUM}\s*%?.*?(?:time|t|years?)\s*[:=]?\s*{_NUM}",
        text,
        re.I | re.S,
    )
    if not m:
        m = re.search(
            rf"interest\s+on\s*{_NUM}\s+at\s*{_NUM}\s*%\s+for\s*{_NUM}",
            text,
            re.I,
        )
    if not m:
        return None
    p, r, t = _d(m.group(1)), _d(m.group(2)), _d(m.group(3))
    si = _money(p * r * t / Decimal(100))
    return _ok(
        result=si,
        formula="SI = P × R × T / 100",
        inputs={"principal": p, "rate_percent": r, "time_years": t},
        steps=[f"SI = {p} × {r} × {t} / 100 = {si}"],
        assumptions=["Simple interest (not compound)."],
    )


def _compound_interest(text: str) -> dict | None:
    if not re.search(r"compound", text, re.I):
        return None
    m = re.search(
        rf"(?:principal|p)\s*[:=]?\s*{_NUM}.*?(?:rate|r)\s*[:=]?\s*{_NUM}\s*%?.*?(?:time|t|years?)\s*[:=]?\s*{_NUM}",
        text,
        re.I | re.S,
    )
    if not m:
        m = re.search(
            rf"compound\s+interest\s+on\s*{_NUM}\s+at\s*{_NUM}\s*%\s+for\s*{_NUM}",
            text,
            re.I,
        )
    if not m:
        return None
    p, r, t = _d(m.group(1)), _d(m.group(2)), _d(m.group(3))
    amount = p * ((Decimal(1) + r / Decimal(100)) ** int(t))
    # For non-integer years use float pow carefully
    if t != int(t):
        amount = _d(float(p) * ((1 + float(r) / 100) ** float(t)))
    ci = _money(amount - p)
    return _ok(
        result=ci,
        formula="A = P(1 + R/100)^T ; CI = A − P (annual compounding)",
        inputs={"principal": p, "rate_percent": r, "time_years": t},
        steps=[
            f"A = {p} × (1 + {r}/100)^{t} = {_money(amount)}",
            f"CI = A − P = {ci}",
        ],
        assumptions=["Annual compounding unless stated otherwise."],
    )


def _emi(text: str) -> dict | None:
    if not re.search(r"\bemi\b", text, re.I):
        return None
    m = re.search(
        rf"(?:principal|loan|p)\s*[:=]?\s*{_NUM}.*?(?:rate|r)\s*[:=]?\s*{_NUM}\s*%?.*?(?:tenure|months?|n)\s*[:=]?\s*{_NUM}",
        text,
        re.I | re.S,
    )
    if not m:
        return None
    p, annual, n = _d(m.group(1)), _d(m.group(2)), _d(m.group(3))
    if n <= 0:
        return _fail("Tenure must be positive.", inputs={"n": n})
    r = annual / Decimal(1200)
    if r == 0:
        emi = _money(p / n)
    else:
        # EMI = P r (1+r)^n / ((1+r)^n - 1)
        factor = (Decimal(1) + r) ** int(n)
        emi = _money(p * r * factor / (factor - Decimal(1)))
    return _ok(
        result=emi,
        formula="EMI = P·r·(1+r)^n / ((1+r)^n − 1); r = annual_rate/1200",
        inputs={"principal": p, "annual_rate_percent": annual, "months": n},
        steps=[f"Monthly rate r = {annual}/1200 = {r}", f"EMI = {emi}"],
        assumptions=["Reducing-balance EMI formula; rate is annual %."],
    )


def _tds_flat(text: str) -> dict | None:
    if not re.search(r"\btds\b", text, re.I):
        return None
    m = re.search(
        rf"tds\s*(?:at|@)?\s*{_NUM}\s*%?\s*(?:on|of)\s*(?:rs\.?\s*)?{_NUM}",
        text,
        re.I,
    )
    if not m:
        return None
    rate, base = _d(m.group(1)), _d(m.group(2))
    tds = _money(base * rate / Decimal(100))
    return _ok(
        result=tds,
        formula="TDS = amount × rate / 100",
        inputs={"amount": base, "rate_percent": rate},
        steps=[f"TDS = {base} × {rate} / 100 = {tds}"],
        warnings=[
            "Flat mathematical TDS only. Statutory section, threshold, "
            "and rate must be verified under current Indian tax law."
        ],
    )


def _gross_net_profit(text: str) -> dict | None:
    m = re.search(
        rf"gross\s+profit.*?sales?\s*[:=]?\s*{_NUM}.*?cogs|cost\s+of\s+goods\s*[:=]?\s*{_NUM}",
        text,
        re.I | re.S,
    )
    if m:
        # try explicit sales and cogs
        sales_m = re.search(rf"sales?\s*[:=]?\s*{_NUM}", text, re.I)
        cogs_m = re.search(
            rf"(?:cogs|cost\s+of\s+goods(?:\s+sold)?)\s*[:=]?\s*{_NUM}",
            text,
            re.I,
        )
        if sales_m and cogs_m:
            sales, cogs = _d(sales_m.group(1)), _d(cogs_m.group(1))
            gp = _money(sales - cogs)
            return _ok(
                result=gp,
                formula="Gross profit = Sales − COGS",
                inputs={"sales": sales, "cogs": cogs},
                steps=[f"GP = {sales} − {cogs} = {gp}"],
            )
    m = re.search(
        rf"net\s+profit.*?{_NUM}.*?{_NUM}",
        text,
        re.I | re.S,
    )
    if re.search(r"net\s+profit", text, re.I):
        gp_m = re.search(rf"gross\s+profit\s*[:=]?\s*{_NUM}", text, re.I)
        exp_m = re.search(rf"expenses?\s*[:=]?\s*{_NUM}", text, re.I)
        if gp_m and exp_m:
            gp, exp = _d(gp_m.group(1)), _d(exp_m.group(1))
            np_ = _money(gp - exp)
            return _ok(
                result=np_,
                formula="Net profit = Gross profit − Expenses",
                inputs={"gross_profit": gp, "expenses": exp},
                steps=[f"NP = {gp} − {exp} = {np_}"],
            )
    return None


def _working_capital(text: str) -> dict | None:
    if not re.search(r"working\s+capital", text, re.I):
        return None
    ca = re.search(rf"current\s+assets?\s*[:=]?\s*{_NUM}", text, re.I)
    cl = re.search(rf"current\s+liabilit(?:y|ies)\s*[:=]?\s*{_NUM}", text, re.I)
    if not ca or not cl:
        return None
    assets, liab = _d(ca.group(1)), _d(cl.group(1))
    wc = _money(assets - liab)
    return _ok(
        result=wc,
        formula="Working capital = Current assets − Current liabilities",
        inputs={"current_assets": assets, "current_liabilities": liab},
        steps=[f"WC = {assets} − {liab} = {wc}"],
    )


def _ratio(text: str) -> dict | None:
    # current ratio = CA / CL
    if re.search(r"current\s+ratio", text, re.I):
        ca = re.search(rf"current\s+assets?\s*[:=]?\s*{_NUM}", text, re.I)
        cl = re.search(rf"current\s+liabilit(?:y|ies)\s*[:=]?\s*{_NUM}", text, re.I)
        if ca and cl:
            a, l = _d(ca.group(1)), _d(cl.group(1))
            if l == 0:
                return _fail("Division by zero: current liabilities are 0.")
            ratio = (a / l).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            return _ok(
                result=ratio,
                formula="Current ratio = Current assets / Current liabilities",
                inputs={"current_assets": a, "current_liabilities": l},
                steps=[f"Current ratio = {a} / {l} = {ratio}"],
            )
    return None


def _percentage_change(text: str) -> dict | None:
    m = re.search(
        rf"(?:percentage|percent)\s+change\s+from\s*{_NUM}\s+to\s*{_NUM}",
        text,
        re.I,
    )
    if not m:
        m = re.search(rf"change\s+from\s*{_NUM}\s+to\s*{_NUM}", text, re.I)
    if not m:
        return None
    old, new = _d(m.group(1)), _d(m.group(2))
    if old == 0:
        return _fail("Cannot compute percentage change from a zero base.")
    pct = _money((new - old) / old * Decimal(100))
    return _ok(
        result=pct,
        formula="% change = (new − old) / old × 100",
        inputs={"old": old, "new": new},
        steps=[f"% change = ({new} − {old}) / {old} × 100 = {pct}%"],
    )


def _sum_chain(text: str) -> dict | None:
    """Sum three or more numbers joined by + / plus / commas (safe, no eval)."""
    cleaned = text.strip()
    # Prefer explicit add/sum phrasing, else a pure a + b + c chain.
    explicit = re.search(
        rf"(?:add|sum|total(?:\s+of)?)\s*:?\s*((?:{_NUM}\s*[\+,]\s*)+{_NUM})",
        cleaned,
        re.I,
    )
    chain = re.search(
        rf"^(?:what\s+is|calculate|compute)?\s*"
        rf"((?:{_NUM}\s*\+\s*){{2,}}{_NUM})\s*\??$",
        cleaned,
        re.I,
    )
    blob = None
    if explicit:
        blob = explicit.group(1)
    elif chain:
        blob = chain.group(1)
    if not blob:
        return None
    nums = [_d(n) for n in re.findall(_NUM, blob)]
    if len(nums) < 3:
        return None
    total = sum(nums, Decimal(0))
    steps = [f"Terms = {', '.join(str(n) for n in nums)}", f"Sum = {total}"]
    return _ok(
        result=_money(total),
        formula="a + b + c + …",
        inputs={"term_count": len(nums), "terms": ", ".join(str(n) for n in nums)},
        steps=steps,
    )


def _add_subtract_multiply_divide(text: str) -> dict | None:
    """Simple binary arithmetic phrases only (safe, no eval)."""
    m = re.search(
        rf"(?:what\s+is|calculate|compute)?\s*{_NUM}\s*([\+\-\*/×÷])\s*{_NUM}\s*\??$",
        text.strip(),
        re.I,
    )
    if not m:
        m = re.search(
            rf"{_NUM}\s+(plus|minus|times|multiplied by|divided by)\s+{_NUM}",
            text,
            re.I,
        )
        if not m:
            return None
        a, word, b = _d(m.group(1)), m.group(2).lower(), _d(m.group(3))
        op = {
            "plus": "+",
            "minus": "-",
            "times": "*",
            "multiplied by": "*",
            "divided by": "/",
        }[word]
    else:
        a, op, b = _d(m.group(1)), m.group(2), _d(m.group(3))
        if op in {"×"}:
            op = "*"
        if op in {"÷"}:
            op = "/"

    try:
        if op == "+":
            result = a + b
            formula = "a + b"
        elif op == "-":
            result = a - b
            formula = "a − b"
        elif op == "*":
            result = a * b
            formula = "a × b"
        elif op == "/":
            if b == 0:
                return _fail("Division by zero.")
            result = a / b
            formula = "a ÷ b"
        else:
            return None
    except (InvalidOperation, ValueError) as exc:
        return _fail(str(exc))

    return _ok(
        result=_money(result) if op != "/" else result.quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        ),
        formula=formula,
        inputs={"a": a, "b": b, "op": op},
        steps=[f"{a} {op} {b} = {result}"],
    )


def format_calculation_answer(details: dict) -> str:
    if not details.get("ok"):
        return (
            f"I could not complete that calculation: "
            f"{details.get('error', 'invalid inputs')}."
        )
    lines = [
        f"**Result:** {details['result']}",
        f"**Formula:** {details['formula']}",
        "**Inputs:** "
        + ", ".join(f"{k}={v}" for k, v in details.get("inputs", {}).items()),
        "**Steps:**",
    ]
    for step in details.get("steps") or []:
        lines.append(f"- {step}")
    for assumption in details.get("assumptions") or []:
        lines.append(f"Assumption: {assumption}")
    # Keep arithmetic answers short — no extra legal disclaimer block.
    for warning in details.get("warnings") or []:
        lines.append(f"Note: {warning}")
    return "\n".join(lines)
