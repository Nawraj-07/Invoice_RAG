"""Deterministic calculation service tests."""

from __future__ import annotations

from app.chat.calc import try_calculate


def test_gst_calculation():
    result = try_calculate("Calculate GST at 18% on 10000")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "1800.00"
    assert "base" in result["inputs"]


def test_percentage_of():
    result = try_calculate("What is 10% of 2500?")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "250.00"


def test_division_by_zero():
    result = try_calculate("100 divided by 0")
    assert result is not None
    assert result["ok"] is False
    assert "zero" in result["error"].lower()


def test_tds_flat_with_warning():
    result = try_calculate("TDS at 1% on 50000")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "500.00"
    assert result["warnings"]


def test_simple_interest():
    result = try_calculate("simple interest on 10000 at 10% for 2 years")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "2000.00"


def test_working_capital():
    result = try_calculate(
        "working capital current assets 80000 current liabilities 30000"
    )
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "50000.00"


def test_sum_chain_three_terms():
    result = try_calculate("Add 12500 + 8750 + 3200.")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "24450.00"


def test_gst_50000_at_18_percent_split():
    """₹50,000 + 18% GST = ₹9,000; total ₹59,000; CGST=SGST=₹4,500."""
    result = try_calculate("Calculate GST at 18% on 50000")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "9000.00"
    steps = " ".join(result.get("steps") or [])
    assert "59000" in steps.replace(",", "") or "59000.00" in steps


def test_non_calc_returns_none():
    assert try_calculate("Who is Amitabh Bachchan?") is None
