"""Round 5 regressions — ITC legal accuracy, timelines, off-topic cites."""

from __future__ import annotations

from app.chat.answer import _scrub_itc_section36_slip
from app.chat.topic_checklists import (
    first_auditor_mandatory_facts,
    itc_mandatory_facts,
    tax_audit_mandatory_facts,
)
from app.ingest.retrieve import _filter_itc_offtopic_banking


def test_itc_facts_forbid_section36_and_auto_2b_ineligibility():
    facts = itc_mandatory_facts()
    assert "Rule 36" in facts
    assert "NEVER say" in facts and "Section 36" in facts
    assert "2A" in facts or "2B" in facts
    assert "automatic ITC ineligibility" in facts.lower() or "automatic" in facts.lower()
    assert "Audit of Banks" in facts or "Guidance Note" in facts


def test_scrub_section36_documentary_slip():
    text = (
        "Under Section 36 of the CGST Rules, ITC documents must be available. "
        "Also Section 16 conditions apply."
    )
    out = _scrub_itc_section36_slip(text)
    assert "Rule 36" in out
    assert "Section 16" in out
    # Must not leave Section 36 tied to documents
    assert "Section 36 of the CGST Rules, ITC documents" not in out


def test_filter_drops_bank_gn_for_itc_query():
    hits = [
        {
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "page_number": 871,
            "text": "Branch reconciliation and GST mentioned in passing.",
        },
        {
            "relative_path": "Audit_Tax/Audit_Tax_0012.pdf",
            "page_number": 112,
            "text": "Input tax credit Section 16 and GSTR-2B reconciliation.",
        },
    ]
    kept = _filter_itc_offtopic_banking(
        "What are ITC conditions under Section 16 and Rule 36?",
        hits,
    )
    assert len(kept) == 1
    assert "Audit_Tax" in kept[0]["relative_path"]
    # Bank GN is hard-banned for ITC even if the chunk mentions Section 16.
    bank_with_itc_text = _filter_itc_offtopic_banking(
        "ITC Section 16 conditions",
        [
            {
                "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
                "page_number": 911,
                "text": "documents required for availing credit (section 36) input tax credit section 16",
            }
        ],
    )
    assert bank_with_itc_text == []


def test_first_auditor_90_days_and_adt1_not_automatic():
    facts = first_auditor_mandatory_facts()
    assert "90 days of the Board's failure" in facts
    assert "first" in facts.lower() and "AGM" in facts
    assert "Do NOT automatically claim Form ADT-1" in facts
    assert "within 30 days" in facts


def test_tax_audit_facts_state_crore_themes_and_fy():
    facts = tax_audit_mandatory_facts()
    assert "₹1 crore" in facts or "1 crore" in facts
    assert "₹10 crore" in facts or "10 crore" in facts
    assert "5%" in facts
    assert "FY/AY" in facts or "assumption" in facts.lower()
    assert "profession" in facts.lower()
