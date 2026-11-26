"""Prompt checklists for common professional topics (R2-8 / Round 1 / Round 3)."""

from __future__ import annotations

import re

_ITC_RE = re.compile(
    r"\b(itc|input\s+tax\s+credit|section\s*16|gstr[\s-]*2b|"
    r"invoice\s+and\s+payment|sufficient\s+for\s+itc)\b",
    re.I,
)
_INVOICE_RE = re.compile(
    r"\b(gst\s+invoice|tax\s+invoice|invoice\s+(mandatory|details|fields)|rule\s*46)\b",
    re.I,
)
_AUDIT_EVIDENCE_RE = re.compile(
    r"\b(audit\s+evidence|assertions?|substantive\s+procedures?|"
    r"existence|completeness|valuation|cut[\s-]?off|rights\s+and\s+obligations|"
    r"reconcil)\b",
    re.I,
)
_TAX_AUDIT_RE = re.compile(
    r"\b(tax\s+audit|44ab|44ad|44ada|presumptive)\b",
    re.I,
)
_FIRST_AUDITOR_RE = re.compile(
    r"\b(first\s+(statutory\s+)?auditor|section\s*139|"
    r"appointment\s+of\s+(the\s+)?(first\s+)?auditor|adt[\s-]?1|"
    r"वैधानिक\s+लेखा\s+परीक्षक)\b",
    re.I,
)
_BANKING_RE = re.compile(
    r"\b(bank(ing)?\s+audit|bank\s+reconcil|brs|nostro|vostro|"
    r"inter[\s-]?branch|suspense\s+account|outstanding\s+entr|"
    r"stale\s+entr|long[\s-]?outstanding)\b",
    re.I,
)
_EXPENSE_RE = re.compile(
    r"\b(expense\s+(discrep|misclass|recognition|mismatch)|supporting\s+documents?|"
    r"voucher|misclassification|fictitious|invoice\s+description)\b",
    re.I,
)
_HINGLISH_GST_RE = re.compile(
    r"\b(gst|itc|invoice|gstr|2b|credit)\b",
    re.I,
)
_INVALID_SECTION_RE = re.compile(
    r"\b(section\s*450|does\s+not\s+exist|invalid\s+section)\b",
    re.I,
)

_STRUCTURE_HINT = """
For complex professional questions (not simple arithmetic), prefer this structure:
1) Direct answer  2) Explanation/reasoning  3) Relevant provisions (if applicable)
4) Practical verification checklist  5) Firm-document evidence (only if retrieved chunks support claims)
6) Limitations / missing evidence. Avoid repeating source banners.
"""

_ITC_CHECKLIST = """
ITC / “is invoice + payment enough?” (CGST Act themes — needs CA / current-law verification;
state Act year and that amendments change):
Do NOT refuse with only “I do not know from indexed firm documents” when the user asks
for legal conditions — give labeled General Knowledge after noting firm evidence status.
Statutory themes (s.16): valid tax invoice/debit note (or prescribed document); receipt of
goods/services; tax actually paid to Government; return furnished; s.16(4) time-limit for the
relevant FY/return period (state assumption if FY unknown).
Documentary themes are under **Rule 36** of the CGST Rules — NEVER call this “Section 36”
as the provision that lists ITC documents.
Rule 37 / 180-day payment-to-supplier: reversal / interest / re-availment themes when
consideration unpaid within the prescribed period — facts matter; do not over-generalise.
s.17(5) blocked credits at high level (examples, not exhaustive).
GSTR-2A / GSTR-2B are reconciliation / communication controls — NOT every mismatch or
supplier filing issue equals automatic ITC ineligibility in every case.
Separate: (A) statutory conditions vs (B) practical verification checks.
Cite firm PDFs only when chunks support the claim; never cite bank Guidance Note for ITC.
"""

_INVOICE_CHECKLIST = """
When listing GST tax invoice fields, separate:
Mandatory (Rule 46 themes — confirm current rule text): supplier name/GSTIN, invoice no/date,
recipient details where required, description/HSN as applicable, taxable value, rate,
tax amounts (CGST/SGST/IGST), place of supply where required.
Commonly included but not always mandatory: T&Cs, bank details, logos, signatures.
Do NOT treat a sample invoice's commercial terms as statutory mandatory fields.
"""

_AUDIT_EVIDENCE_CHECKLIST = """
Map procedures to assertions where relevant:
existence/occurrence, completeness, accuracy, valuation/allocation, rights & obligations,
cut-off, presentation/disclosure. Tie each procedure to the account balance and assessed risk.
Distinguish management representations from independently obtained audit evidence
(confirmations, inspection, recalculation, analytical procedures, subsequent events).
Nature/timing/extent depend on risk and SA framework. Label as general_knowledge unless
firm docs are cited for firm-specific policy.
"""

_TAX_AUDIT_CHECKLIST = """
Income-tax tax audit (Income-tax Act, 1961 — ask for FY/AY or state the assumption clearly):
s.44AB: distinguish business turnover vs profession gross receipts; explain general and
enhanced thresholds (cash receipt/payment conditions) only as registry/CA-verify figures —
never present outdated or historical thresholds as confirmed current law without disclosure.
Distinguish presumptive schemes (s.44AD / s.44ADA) and their conditions from tax-audit triggers.
Distinguish Income-tax tax audit from Companies Act statutory audit under company law.
Do NOT invent unsupported claims that a prior-year tax audit automatically forces audit in
later years without stating the statutory basis and verification need.
If live authoritative verification is unavailable, say so. Do not invent figures or dates.
"""

_FIRST_AUDITOR_CHECKLIST = """
First statutory auditor (Companies Act, 2013 s.139(6) — needs CA verification of current text):
CORRECT workflow themes:
- Board appoints first auditor within 30 days of registration.
- If Board fails, Board informs the members.
- Members appoint at an EGM within 90 days of the Board's failure.
- First auditor holds office until conclusion of the first AGM.
Also: s.141 eligibility/disqualification; written consent and eligibility certificate;
filing obligations (e.g. ADT-1) — verify whether legally required for this first-auditor
situation from current Audit and Auditors Rules; do not equate practice with statute.
Do NOT cite Director Appointment Rules. Do NOT use a 30-day members/EGM window.
"""

_EXPENSE_CHECKLIST = """
Expense description vs booked expense / discrepancy:
Distinguish (1) misclassification (wrong GL/nature), (2) incorrect or incomplete documentation,
(3) potentially fictitious or unsupported expense (no evidence service/goods received).
Verify nature of service: contracts, POs, invoices matching description, service-delivery
evidence, approvals, payment records. Note tax implications at a high level only if relevant.
Management confirmation alone is NOT sufficient audit evidence.
Do not introduce Ind AS / accounting standards unless you briefly state why they are relevant.
Do not cite unrelated banking pages.
"""

_HINGLISH_GST_CHECKLIST = """
Hinglish GST / ITC: search firm GST material first; keep ITC/GSTR-2B terms; reply in user register.
List red flags as risk indicators — NOT automatic proof of violation.
Records checklist: invoice, receipt of goods/services, 2A/2B reconciliation, supplier reporting,
payment (incl. 180-day themes), business use, blocked credits, time limits.
Do NOT treat every GSTR-2B mismatch or supplier filing issue as automatic ITC ineligibility.
State clearly when indexed firm documents lack sufficient evidence. Label source.
"""

_BANKING_CHECKLIST = """
Banking / branch audit — list specific auditor procedures (inspect, not only risk labels):
BRS; long-outstanding/stale entries; ageing and subsequent clearance; suspense;
inter-branch/inter-office; reconciliation differences; unusual JEs; supporting docs;
maker-checker / IFC over reconciliations; nostro/vostro where relevant.
When firm Guidance Note on Audit of Banks chunks support a claim, cite exact relative_path
and page. Do not attach a banking citation merely because the word \"reconciliation\" appears.
Never invent RBI circular numbers. If no supporting passage, say so, then labelled GK.
"""

_INVALID_SECTION_CHECKLIST = """
Invalid / doubtful legal section: verify Act and provision; do not treat local registry range
alone as full authoritative proof. Do not automatically suggest a general penalty section.
Identify alleged contravention, period, facts, and framework. Separate legal facts from
assumptions. If authoritative verification is unavailable, say so clearly.
"""


def itc_mandatory_facts() -> str:
    """High-priority ITC themes — Round 5 legal accuracy."""
    return (
        "MANDATORY ITC THEMES (CGST Act / Rules — needs CA / current-law "
        "verification for the applicable FY; do not invent notifications):\n"
        "1) s.16 themes: possession of valid tax invoice/debit note (or "
        "prescribed document); receipt of goods/services; tax paid to "
        "Government; return furnished.\n"
        "2) s.16(4) time-limit themes — state FY/return-period assumption; "
        "confirm current text (often framed around return for September of "
        "following FY vs annual return — verify for the year asked).\n"
        "3) Documentary themes are **Rule 36** (CGST Rules). NEVER say "
        "“Section 36” is the provision listing ITC documents.\n"
        "4) Rule 37 / 180-day payment: unpaid consideration may require "
        "reversal (and interest themes); re-availment when later paid — "
        "facts matter.\n"
        "5) s.17(5) blocked credits (high-level examples only).\n"
        "6) GSTR-2A/2B and supplier reporting are controls — do NOT treat "
        "every 2B mismatch or supplier default as automatic ITC ineligibility.\n"
        "7) Never cite Guidance Note on Audit of Banks for ITC claims. "
        "If firm GST evidence is absent, say so, then give labelled GK."
    )


def tax_audit_mandatory_facts() -> str:
    """High-priority themes for s.44AB answers."""
    return (
        "MANDATORY TAX-AUDIT THEMES (Income-tax Act, 1961 — ask for FY/AY or "
        "explicitly state the assumption; needs CA verification; do not present "
        "historical thresholds as confirmed current law):\n"
        "1) Distinguish business turnover/gross receipts from professional "
        "gross receipts.\n"
        "2) Business theme: ₹1 crore general threshold (confirm for the FY).\n"
        "3) Enhanced business theme: ₹10 crore where cash receipts and cash "
        "payments each do not exceed 5% of respective totals (confirm exact "
        "statutory wording for the FY).\n"
        "4) Profession gross-receipts threshold — verify the figure applicable "
        "to the specified year (do not silently use an outdated number).\n"
        "5) s.44AD / s.44ADA presumptive conditions vs tax-audit triggers — "
        "no blanket claims.\n"
        "6) Distinguish Income-tax tax audit from Companies Act statutory audit.\n"
        "7) Do not invent prior-year automatic audit carry-forward rules."
    )


def first_auditor_mandatory_facts() -> str:
    """Hard workflow themes for s.139(6) — used as high-priority prompt facts."""
    return (
        "MANDATORY WORKFLOW THEMES (Companies Act, 2013 s.139(6) — confirm "
        "current official text; needs CA verification; do not invent alternatives):\n"
        "1) Board of Directors appoints the first auditor within 30 days of "
        "registration/incorporation.\n"
        "2) If the Board fails to appoint within that period, the Board must "
        "inform the members of the company.\n"
        "3) Members appoint the first auditor at an extraordinary general "
        "meeting (EGM) within 90 days of the Board's failure to appoint.\n"
        "4) The first auditor holds office until the conclusion of the first "
        "annual general meeting (AGM).\n"
        "Also cover s.141 eligibility/disqualification, written consent and "
        "eligibility certificate, and Board vs members vs company "
        "responsibilities. "
        "CRITICAL: Do NOT automatically claim Form ADT-1 is legally required "
        "for every first-auditor appointment. Distinguish first auditor from "
        "subsequent appointments. State that applicable filing must be verified "
        "from the current Companies (Audit and Auditors) Rules / MCA practice "
        "for the specific fact pattern. "
        "Do NOT cite Director Appointment Rules for auditor appointment. "
        "Do NOT use a 30-day members/EGM deadline — the members' EGM window "
        "is 90 days from the Board's failure."
    )


def checklist_prompt_addon(question: str, *, enabled: bool = True) -> str:
    if not enabled:
        return ""
    q = question or ""
    parts: list[str] = [_STRUCTURE_HINT.strip()]
    if _ITC_RE.search(q) or detect_hinglish_gst(q):
        parts.append(_ITC_CHECKLIST.strip())
    if _INVOICE_RE.search(q):
        parts.append(_INVOICE_CHECKLIST.strip())
    if _AUDIT_EVIDENCE_RE.search(q):
        parts.append(_AUDIT_EVIDENCE_CHECKLIST.strip())
    if _TAX_AUDIT_RE.search(q):
        parts.append(_TAX_AUDIT_CHECKLIST.strip())
    if _FIRST_AUDITOR_RE.search(q):
        parts.append(_FIRST_AUDITOR_CHECKLIST.strip())
    if _BANKING_RE.search(q):
        parts.append(_BANKING_CHECKLIST.strip())
    if _EXPENSE_RE.search(q):
        parts.append(_EXPENSE_CHECKLIST.strip())
    if detect_hinglish_gst(q) and not _ITC_RE.search(q):
        parts.append(_HINGLISH_GST_CHECKLIST.strip())
    if _INVALID_SECTION_RE.search(q):
        parts.append(_INVALID_SECTION_CHECKLIST.strip())
    return ("\n" + "\n".join(parts)) if len(parts) > 1 else ("\n" + parts[0])


def detect_hinglish_gst(question: str) -> bool:
    from app.chat.language import detect_language

    lang = detect_language(question or "")
    return lang in {"hi", "hinglish"} and bool(_HINGLISH_GST_RE.search(question or ""))
