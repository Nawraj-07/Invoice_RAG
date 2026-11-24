"""Tests for the legal provision verifier (R2-1)."""

from __future__ import annotations

from app.chat.legal_verifier import (
    apply_legal_verifier,
    extract_section_mentions,
    verify_legal_claims,
)


def test_section_450_cgst_blocked():
    answer = (
        "Under Section 450 of the CGST Act, a general penalty of ₹25,000 "
        "may be imposed for contraventions."
    )
    result = verify_legal_claims(
        answer,
        retrieved_texts=[],
        question="Explain Section 450 of the CGST Act and its penalty",
    )
    assert result["ok"] is False
    assert any(b["number"] == "450" for b in result["blocked"])
    assert "does not exist" in result["answer"].lower() or "1–174" in result["answer"]
    assert "125" in result["answer"]


def test_section_125_cgst_allowed_from_registry():
    answer = (
        "Section 125 of the CGST Act provides for a general penalty "
        "(confirm current text; needs CA verification)."
    )
    result = verify_legal_claims(
        answer,
        retrieved_texts=[],
        question="What is the general penalty under CGST?",
    )
    assert result["ok"] is True
    assert result["answer"] == answer
    assert any(a["number"] == "125" for a in result["allowed"])


def test_section_allowed_when_present_in_chunks_even_if_unusual():
    # If the corpus literally cites a section, allow it (evidence-based).
    answer = "Per Section 99 of the CGST Act as quoted in the file…"
    chunks = ["…. Section 99 …. National Appellate Authority …"]
    result = verify_legal_claims(
        answer,
        retrieved_texts=chunks,
        question="What does CGST Section 99 cover?",
    )
    assert result["ok"] is True


def test_apply_legal_verifier_respects_disabled_flag():
    bad = "Section 450 of the CGST Act imposes a ₹25,000 penalty."
    out, warnings = apply_legal_verifier(
        bad,
        question="Explain Section 450 of the CGST Act",
        enabled=False,
    )
    assert out == bad
    assert warnings == []


def test_extract_mentions_finds_cgst_section():
    mentions = extract_section_mentions(
        "Explain Section 450 of the CGST Act and its penalty"
    )
    assert any(m["number"] == "450" for m in mentions)


def test_section_44ab_not_truncated_to_44a():
    answer = (
        "Tax audit under Section 44AB of the Income-tax Act, 1961 applies "
        "when business turnover exceeds ₹1 crore (subject to conditions)."
    )
    result = verify_legal_claims(
        answer,
        retrieved_texts=[],
        question="Hamare documents ke hisaab se tax audit kab applicable hota hai?",
    )
    assert result["ok"] is True
    assert any(a["number"] == "44AB" for a in result["allowed"])
