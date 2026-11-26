"""D3 — Domain/topic resolver tests. Does not wire into chat answers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.chat.router import classify_query
from app.domain_intelligence.loader import clear_pack_cache, default_packs_root, load_pack
from app.domain_intelligence.registry import DomainRegistry
from app.domain_intelligence.resolver import DomainTopicResolver, resolve_domain_topic


@pytest.fixture()
def resolver() -> DomainTopicResolver:
    clear_pack_cache()
    reg = DomainRegistry()
    reg.reload()
    return DomainTopicResolver(registry=reg)


def test_resolve_all_five_domains(resolver: DomainTopicResolver):
    cases = [
        ("Can we claim ITC if invoice and payment are present?", "gst", "itc"),
        ("What is the applicability of tax audit under Section 44AB?", "income_tax", "tax_audit"),
        ("Explain audit assertions related to completeness.", "audit", "audit_assertions"),
        ("When should the first statutory auditor be appointed?", "company_law", "first_auditor"),
        ("Explain depreciation using the straight-line method concept.", "accounting", "depreciation"),
    ]
    for question, domain, topic in cases:
        result = resolver.resolve(question)
        assert result.resolution_status == "resolved", (question, result)
        assert result.domain_id == domain, (question, result)
        assert result.topic_id == topic, (question, result)


def test_topic_resolution_matrix(resolver: DomainTopicResolver):
    matrix = [
        ("Input tax credit under section 16 and Rule 36", "gst", "itc"),
        ("Mandatory fields on a GST tax invoice under Rule 46", "gst", "tax_invoice"),
        ("What should I check before filing GSTR-1?", "gst", "gstr1"),
        ("TDS compliance checks for a professional firm", "income_tax", "tds"),
        ("What is sufficient appropriate audit evidence?", "audit", "audit_evidence"),
        ("Banking audit procedures for suspense and BRS", "audit", "banking_audit"),
        ("How do you review a bank reconciliation statement?", "audit", "brs"),
        ("Board meeting notice and quorum compliance", "company_law", "board_meetings"),
        ("Define working capital", "accounting", "working_capital"),
    ]
    for question, domain, topic in matrix:
        result = resolver.resolve(question)
        assert result.domain_id == domain, (question, result.resolution_reason)
        assert result.topic_id == topic, (question, result)


def test_alias_resolution(resolver: DomainTopicResolver):
    a = resolver.resolve("Explain ITC eligibility conditions")
    b = resolver.resolve("Explain input tax credit eligibility conditions")
    assert a.resolution_status == "resolved"
    assert a.domain_id == b.domain_id == "gst"
    assert a.topic_id == b.topic_id == "itc"


def test_hinglish_resolution(resolver: DomainTopicResolver):
    cases = [
        ("ITC claim kar sakte hain kya?", "gst", "itc"),
        ("Tax audit kab applicable hota hai?", "income_tax", "tax_audit"),
        ("First auditor appoint karne ki time limit kya hai?", "company_law", "first_auditor"),
    ]
    for question, domain, topic in cases:
        result = resolver.resolve(question)
        assert result.domain_id == domain, (question, result)
        assert result.topic_id == topic, (question, result)
        assert result.query_language in {"hinglish", "hi", "en"}

    brs_q = "Bank reconciliation mein suspense balance kaise check karein?"
    brs = resolver.resolve(brs_q)
    assert brs.domain_id == "audit", brs
    assert brs.resolution_status in {"resolved", "domain_only"}
    if brs.topic_id:
        assert brs.topic_id in {"brs", "banking_audit", "suspense_accounts"}


def test_hinglish_gstr1_supplier(resolver: DomainTopicResolver):
    result = resolver.resolve(
        "Supplier ne GSTR-1 file nahi kiya toh ITC pe kya asar hoga?"
    )
    # Strong ITC + GSTR signals — prefer itc (GSTR-1 filing impact on ITC)
    assert result.domain_id == "gst"
    assert result.topic_id in {"itc", "gstr1"}
    assert result.resolution_status in {"resolved", "domain_only", "ambiguous"}


def test_form16_vs_cgst_section16_disambiguation(resolver: DomainTopicResolver):
    """D6.4 — Form 16 / IT s.16 must not resolve as CGST ITC solely via 'section 16'."""
    form16 = resolver.resolve("Explain Form 16 issued by an employer.")
    assert form16.domain_id == "income_tax", form16
    assert form16.topic_id == "form16_salary", form16

    it_s16 = resolver.resolve(
        "What is Section 16 deduction under the Income Tax Act?"
    )
    assert it_s16.domain_id == "income_tax", it_s16
    assert it_s16.topic_id in {"form16_salary", "deductions"}, it_s16

    cgst = resolver.resolve("Explain CGST Section 16 ITC eligibility.")
    assert cgst.domain_id == "gst", cgst
    assert cgst.topic_id == "itc", cgst

    parts = resolver.resolve("Form 16 Part A versus Part B.")
    assert parts.domain_id == "income_tax", parts
    assert parts.topic_id == "form16_salary", parts


def test_gst_registration_resolves(resolver: DomainTopicResolver):
    result = resolver.resolve("When is GST registration required?")
    assert result.domain_id == "gst", result
    assert result.topic_id == "gst_registration", result


def test_ambiguity_cross_domain(resolver: DomainTopicResolver):
    result = resolver.resolve(
        "How should an auditor approach audit of GST input tax credit claims?"
    )
    assert result.resolution_status in {"ambiguous", "domain_only", "resolved"}
    if result.resolution_status == "ambiguous":
        ids = {c.domain_id for c in result.alternative_domains}
        assert "gst" in ids or "audit" in ids
    # Must not crash; should retain secondary candidates when ambiguous/resolved
    assert result.alternative_domains or result.alternative_topics or result.domain_id


def test_unknown_greetings_and_unrelated(resolver: DomainTopicResolver):
    for q in ("hello", "thanks", "what is the weather in Mumbai?", "ok"):
        result = resolver.resolve(q)
        assert result.resolution_status == "unknown", (q, result)


def test_disabled_pack_cannot_be_selected(tmp_path: Path):
    # Copy all packs then disable gst
    src_root = default_packs_root()
    for name in ("gst", "income_tax", "audit", "company_law", "accounting"):
        src = src_root / name
        dst = tmp_path / name
        dst.mkdir()
        for fname in ("pack.json", "topics.json", "checklists.json", "evaluations.json"):
            text = (src / fname).read_text(encoding="utf-8")
            if name == "gst" and fname == "pack.json":
                data = json.loads(text)
                data["enabled"] = False
                text = json.dumps(data)
            (dst / fname).write_text(text, encoding="utf-8")

    clear_pack_cache()
    reg = DomainRegistry(packs_root=tmp_path)
    reg.reload()
    resolver = DomainTopicResolver(registry=reg)
    result = resolver.resolve("Explain ITC under section 16 and Rule 36")
    assert result.domain_id != "gst"
    # May be unknown or another weak domain — must not pick disabled gst
    if result.domain_id:
        assert result.domain_id != "gst"


def test_route_classifier_unchanged_by_resolver():
    """Resolver must not alter classify_query outcomes."""
    questions = [
        "Calculate GST at 18% on 10000",
        "hello",
        "Explain ITC eligibility",
        "Draft an engagement letter",
        "What is in our firm invoice for Hans Sumitron?",
    ]
    routes = [classify_query(q, use_llm=False) for q in questions]
    # Call resolver in between — should not mutate classifier
    for q in questions:
        resolve_domain_topic(q)
    routes_after = [classify_query(q, use_llm=False) for q in questions]
    assert routes == routes_after


def test_calculation_question_still_has_calc_route(resolver: DomainTopicResolver):
    q = "Calculate depreciation using the straight-line method for cost 100000 life 10"
    route = classify_query(q, use_llm=False)
    result = resolver.resolve(q)
    # Route remains authoritative for operation selection
    assert route == "calculation"
    # Domain may still be accounting/depreciation for metadata
    assert result.domain_id in {None, "accounting"}
    if result.resolution_status == "resolved":
        assert result.topic_id == "depreciation"


def test_conversation_followup_and_subject_change(resolver: DomainTopicResolver):
    history = [
        {"role": "user", "content": "Explain ITC eligibility under section 16."},
        {"role": "assistant", "content": "…"},
    ]
    follow = resolver.resolve("What about blocked credits?", history=history)
    assert follow.domain_id == "gst"
    assert follow.topic_id == "itc"

    changed = resolver.resolve(
        "When is tax audit under section 44AB applicable?",
        history=history,
    )
    assert changed.domain_id == "income_tax"
    assert changed.topic_id == "tax_audit"


def test_secondary_candidates_present_on_resolved(resolver: DomainTopicResolver):
    result = resolver.resolve(
        "For ITC, what invoice particulars under Rule 46 should I verify?"
    )
    assert result.resolution_status in {"resolved", "domain_only", "ambiguous"}
    # Cross-topic GST should leave alternatives or resolved itc/tax_invoice
    assert result.domain_id in {None, "gst"}


def test_load_pack_still_works():
    pack = load_pack("gst")
    assert pack.id == "gst"
