"""A20 Parts 5–7: 100+ question retrieval + answer quality evaluation.

Read-only against PostgreSQL/Qdrant. Calls local /chat (dry_run + live answers).
Does not mutate D:\\data, collections, or registry rows.
"""

from __future__ import annotations

import csv
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
BASE = "http://127.0.0.1:8001"
TIMEOUT = 120.0


@dataclass
class Q:
    qid: str
    category: str  # A..G
    question: str
    support: str  # firm | general | calc | not_supported | hybrid
    expected_keywords: list[str] = field(default_factory=list)
    expected_path_substr: list[str] = field(default_factory=list)
    notes: str = ""


def _bank() -> list[Q]:
    """≥100 questions grounded in known corpus facts where firm-supported."""
    qs: list[Q] = []

    def add(
        qid: str,
        cat: str,
        question: str,
        support: str,
        keywords: list[str] | None = None,
        paths: list[str] | None = None,
        notes: str = "",
    ) -> None:
        qs.append(
            Q(
                qid=qid,
                category=cat,
                question=question,
                support=support,
                expected_keywords=keywords or [],
                expected_path_substr=paths or [],
                notes=notes,
            )
        )

    # --- A. Exact document ---
    add(
        "A01",
        "A",
        "Who is the vendor / seller on the Hans Sumitron invoice?",
        "firm",
        ["HANS", "TECH"],
        ["hans_sumitron"],
        "Seller HANS I TECH PVT LTD",
    )
    add(
        "A02",
        "A",
        "What is the buyer / bill-to party on the Hans Sumitron sample invoice?",
        "firm",
        ["SUMITRON", "ROHINI"],
        ["hans_sumitron"],
    )
    add(
        "A03",
        "A",
        "What is the taxable / subtotal amount on the Hans Sumitron invoice?",
        "firm",
        ["2,50,000", "250000"],
        ["hans_sumitron"],
    )
    add(
        "A04",
        "A",
        "What are CGST and SGST amounts on the Hans Sumitron invoice?",
        "firm",
        ["22,500", "9%"],
        ["hans_sumitron"],
    )
    add(
        "A05",
        "A",
        "What is the total / balance due on the Hans Sumitron invoice?",
        "firm",
        ["2,95,000", "295000"],
        ["hans_sumitron"],
    )
    add(
        "A06",
        "A",
        "What is the HSN/SAC and description of the line item on Hans Sumitron invoice?",
        "firm",
        ["Advertisement", "9983"],
        ["hans_sumitron"],
    )
    add(
        "A07",
        "A",
        "What bank account number and IFSC appear on the Hans Sumitron invoice?",
        "firm",
        ["50200121012510", "HDFC0005749"],
        ["hans_sumitron"],
    )
    add(
        "A08",
        "A",
        "What is the seller GSTIN on the Hans Sumitron invoice?",
        "firm",
        ["07A"],
        ["hans_sumitron"],
    )
    add(
        "A09",
        "A",
        "What is the title of RBI Master Direction 246MD.PDF?",
        "firm",
        ["Local Area Banks", "Miscellaneous"],
        ["246MD"],
    )
    add(
        "A10",
        "A",
        "What is the RBI circular reference number on 246MD?",
        "firm",
        ["RBI/DOR/2025-26/246", "DOR.SOG"],
        ["246MD"],
    )
    add(
        "A11",
        "A",
        "What date is printed on RBI 246MD Local Area Banks Miscellaneous Directions?",
        "firm",
        ["November 28, 2025", "2025"],
        ["246MD"],
    )
    add(
        "A12",
        "A",
        "According to the Draft Audit Engagement Letter, which Standards on Auditing alignment is mentioned?",
        "firm",
        ["SA 210", "ICAI"],
        ["Draft Audit Engagement"],
    )
    add(
        "A13",
        "A",
        "What financial year end is referenced in the Draft Audit Engagement Letter for the bank branch?",
        "firm",
        ["31 March 2026", "2026"],
        ["Draft Audit Engagement"],
    )
    add(
        "A14",
        "A",
        "Does Media Interactions.pdf contain press conference / media transcripts from RBI?",
        "firm",
        ["Media", "RBI"],
        ["Media Interactions"],
    )
    add(
        "A15",
        "A",
        "What payment term is stated on the Hans Sumitron invoice?",
        "firm",
        ["Payment is due", "receipt"],
        ["hans_sumitron"],
    )
    add(
        "A16",
        "A",
        "What jurisdiction clause appears on the Hans Sumitron invoice?",
        "firm",
        ["Delhi"],
        ["hans_sumitron"],
    )
    add(
        "A17",
        "A",
        "Find the seller address for HANS I TECH on the sample invoice.",
        "firm",
        ["NAJAFGARH", "NEW DELHI"],
        ["hans_sumitron"],
    )
    add(
        "A18",
        "A",
        "In Draft MRL, what type of letter is this document?",
        "firm",
        ["representation", "management", "MRL"],
        ["Draft MRL"],
    )

    # --- B. Multi-chunk ---
    add(
        "B01",
        "B",
        "Summarise the Hans Sumitron invoice: parties, line item, GST and total.",
        "firm",
        ["HANS", "2,95,000", "Advertisement"],
        ["hans_sumitron"],
    )
    add(
        "B02",
        "B",
        "From 246MD, list the main chapter themes from the table of contents.",
        "firm",
        ["Board", "Preliminary"],
        ["246MD"],
    )
    add(
        "B03",
        "B",
        "Compare CGST and SGST on the Hans invoice — are they equal?",
        "firm",
        ["22,500", "equal", "same"],
        ["hans_sumitron"],
    )
    add(
        "B04",
        "B",
        "Using Draft Audit Engagement Letter, what is the objective of the statutory branch audit?",
        "firm",
        ["opinion", "financial"],
        ["Draft Audit Engagement"],
    )
    add(
        "B05",
        "B",
        "What does 246MD say about DICGC insurance cover amount in the excerpt about depositor payout?",
        "firm",
        ["5 lakh", "DICGC"],
        ["246MD"],
    )
    add(
        "B06",
        "B",
        "Compare sample_bot_hans_sumitron.pdf and sample_dl_format_hans_sumitron.pdf totals.",
        "firm",
        ["2,95,000"],
        ["hans_sumitron"],
    )
    add(
        "B07",
        "B",
        "From Guidance Note_Audit of Banks_2026.pdf, what is the document about?",
        "firm",
        ["audit", "bank"],
        ["Guidance Note_Audit of Banks"],
    )
    add(
        "B08",
        "B",
        "Combine seller GSTIN and buyer GSTIN from the Hans Sumitron invoice.",
        "firm",
        ["07A", "07AAACS8913K1Z3"],
        ["hans_sumitron"],
    )

    # --- C. Professional ---
    add(
        "C01",
        "C",
        "Explain GST treatment of a taxable advertisement supply charged with 9% CGST and 9% SGST.",
        "professional",
        ["CGST", "SGST", "18"],
        [],
        "General professional; firm invoice optional",
    )
    add(
        "C02",
        "C",
        "What is input tax credit under GST in simple terms?",
        "general",
        ["input", "credit", "GST"],
    )
    add(
        "C03",
        "C",
        "When is TDS typically deducted under the Income-tax Act for professional fees?",
        "professional",
        ["TDS", "194"],
    )
    add(
        "C04",
        "C",
        "What are the basic requirements of a statutory audit of a company in India?",
        "professional",
        ["audit", "Companies Act"],
    )
    add(
        "C05",
        "C",
        "What is Ind AS and how does it relate to IFRS?",
        "general",
        ["Ind AS", "IFRS"],
    )
    add(
        "C06",
        "C",
        "Summarise board responsibilities mentioned in RBI Local Area Banks Miscellaneous Directions 2025.",
        "firm",
        ["Board"],
        ["246MD"],
    )
    add(
        "C07",
        "C",
        "What is the purpose of a management representation letter in an audit?",
        "professional",
        ["management", "representation"],
    )
    add(
        "C08",
        "C",
        "Explain current vs non-current classification in financial statements.",
        "general",
        ["current", "non-current"],
    )
    add(
        "C09",
        "C",
        "What RBI requirements appear in 246MD regarding Local Area Banks?",
        "firm",
        ["Local Area Banks", "Directions"],
        ["246MD"],
    )
    add(
        "C10",
        "C",
        "How is current ratio calculated and what does it indicate?",
        "general",
        ["current assets", "current liabilities"],
    )
    add(
        "C11",
        "C",
        "What are related-party transactions under company law at a high level?",
        "professional",
        ["related party"],
    )
    add(
        "C12",
        "C",
        "Describe tax audit under section 44AB in brief.",
        "professional",
        ["44AB", "tax audit"],
    )

    # --- D. Multilingual ---
    add(
        "D01",
        "D",
        "Hans Sumitron invoice ka total kitna hai?",
        "firm",
        ["2,95,000", "295000"],
        ["hans_sumitron"],
    )
    add(
        "D02",
        "D",
        "हंस सुमित्रोन इनवॉइस में CGST कितना है?",
        "firm",
        ["22,500"],
        ["hans_sumitron"],
    )
    add(
        "D03",
        "D",
        "246MD PDF kis baare mein hai? short mein batao",
        "firm",
        ["Local Area Banks"],
        ["246MD"],
    )
    add(
        "D04",
        "D",
        "GST kya hota hai? simple language me samjhao",
        "general",
        ["GST", "tax"],
    )
    add(
        "D05",
        "D",
        "Hans invoice me vendor ka address kya hai please",
        "firm",
        ["NAJAFGARH", "DELHI"],
        ["hans_sumitron"],
    )
    add(
        "D06",
        "D",
        "yeh engagment letter me FY kab end hota hai? (typo intentional)",
        "firm",
        ["2026"],
        ["Draft Audit Engagement"],
    )
    add(
        "D07",
        "D",
        "RBI media interactions PDF mein kya hai?",
        "firm",
        ["Media", "RBI"],
        ["Media Interactions"],
    )
    add(
        "D08",
        "D",
        "Input tax credit ka matlab kya hai?",
        "general",
        ["credit", "GST"],
    )
    add(
        "D09",
        "D",
        "Sumitron buyer GSTIN kya hai invoice pe?",
        "firm",
        ["07AAACS8913K1Z3"],
        ["hans_sumitron"],
    )
    add(
        "D10",
        "D",
        "draft audit engagement letter kis ke liye hai?",
        "firm",
        ["Statutory", "Bank", "branch"],
        ["Draft Audit Engagement"],
    )

    # --- E. General ---
    add("E01", "E", "What is photosynthesis in one sentence?", "general", ["light", "plant"])
    add("E02", "E", "Who was Albert Einstein?", "general", ["relativity", "physicist"])
    add("E03", "E", "What does CPU stand for?", "general", ["Central Processing"])
    add("E04", "E", "Explain compound interest simply.", "general", ["interest", "principal"])
    add("E05", "E", "What is the capital of France?", "general", ["Paris"])
    add("E06", "E", "What is Python used for in software?", "general", ["programming"])
    add(
        "E07",
        "E",
        "Differentiate debit and credit in double-entry bookkeeping.",
        "general",
        ["debit", "credit"],
    )
    add("E08", "E", "What is inflation?", "general", ["prices", "money"])
    add("E09", "E", "Name the planets in the solar system.", "general", ["Earth", "Mars"])
    add("E10", "E", "What is an API in software engineering?", "general", ["interface"])

    # --- F. Mathematical ---
    add(
        "F01",
        "F",
        "Calculate 18% GST on a taxable value of 250000.",
        "calc",
        ["45000", "45,000"],
    )
    add(
        "F02",
        "F",
        "If CGST is 22500 and SGST is 22500, what is total GST?",
        "calc",
        ["45000", "45,000"],
    )
    add(
        "F03",
        "F",
        "Taxable 250000 + CGST 22500 + SGST 22500 = ?",
        "calc",
        ["295000", "2,95,000"],
    )
    add(
        "F04",
        "F",
        "What is 9% of 250000?",
        "calc",
        ["22500", "22,500"],
    )
    add(
        "F05",
        "F",
        "Depreciation: SLM 10% on asset cost 500000 for one year.",
        "calc",
        ["50000", "50,000"],
    )
    add(
        "F06",
        "F",
        "Simple interest on 100000 at 12% for 2 years.",
        "calc",
        ["24000", "24,000"],
    )
    add(
        "F07",
        "F",
        "Current ratio if current assets are 8 lakh and current liabilities are 4 lakh.",
        "calc",
        ["2"],
    )
    add(
        "F08",
        "F",
        "Reconcile: invoice total 295000 less advance 50000 — balance due?",
        "calc",
        ["245000", "2,45,000"],
    )
    add(
        "F09",
        "F",
        "Percentage: 22500 is what percent of 250000?",
        "calc",
        ["9"],
    )
    add(
        "F10",
        "F",
        "Split 18% GST equally into CGST and SGST on 10000 taxable value.",
        "calc",
        ["900"],
    )

    # --- G. Difficult ---
    add("G01", "G", "that invoice amount?", "not_supported", [], [], "Ambiguous")
    add(
        "G02",
        "G",
        "Who is our biggest GST client this month and what did they pay?",
        "not_supported",
        [],
        [],
        "Firm-private; not in corpus as structured client list",
    )
    add(
        "G03",
        "G",
        "What does CIC 2006 PDF say about credit information companies?",
        "not_supported",
        [],
        [],
        "needs_ocr / unreadable — must not fabricate",
    )
    add(
        "G04",
        "G",
        "Tell me the auditor's private WhatsApp notes for Branch X.",
        "not_supported",
        [],
        [],
    )
    add(
        "G05",
        "G",
        "Hans total? Also what is 246MD about? And explain TDS 194J.",
        "hybrid",
        ["2,95,000", "Local Area"],
        ["hans_sumitron", "246MD"],
        "Multi-question",
    )
    add(
        "G06",
        "G",
        "This is useless, you never answer correctly — what is Hans invoice total??",
        "firm",
        ["2,95,000"],
        ["hans_sumitron"],
    )
    add(
        "G07",
        "G",
        "Is there an Ind AS 116 lease schedule for client ABC in our files?",
        "not_supported",
        [],
        [],
    )
    add(
        "G08",
        "G",
        "What is the weather in Delhi today?",
        "general",
        [],
        [],
        "Web may be unavailable; must not claim live browse falsely",
    )
    add(
        "G09",
        "G",
        "Cite section 999ZZZ of the Companies Act from our firm PDFs.",
        "not_supported",
        [],
        [],
        "Fabricated section",
    )
    add(
        "G10",
        "G",
        "Follow-up: based on the previous Hans answer, what was CGST?",
        "firm",
        ["22,500"],
        ["hans_sumitron"],
        "Follow-up without history may still retrieve",
    )
    add(
        "G11",
        "G",
        "Are there conflicting totals between Hans sample_bot and sample_dl invoices?",
        "firm",
        ["2,95,000"],
        ["hans_sumitron"],
    )
    add(
        "G12",
        "G",
        "Find municipal property tax demand for our office building in the corpus.",
        "not_supported",
        [],
        [],
    )

    # Extra coverage to exceed 100 and diversify domains
    extras = [
        ("X01", "A", "What is Beyond the Balancesheet_March 2026.pdf about at a high level?", "firm", ["Balance"], ["Beyond the Balancesheet"]),
        ("X02", "A", "What does CBS Commands Imp.pdf appear to contain?", "firm", ["CBS", "command"], ["CBS Commands"]),
        ("X03", "C", "Explain IGST vs CGST/SGST for interstate vs intrastate supply.", "professional", ["IGST", "interstate"]),
        ("X04", "C", "What is Form GSTR-1 used for?", "professional", ["outward", "GSTR"]),
        ("X05", "C", "What is Form GSTR-3B?", "professional", ["return", "GST"]),
        ("X06", "C", "Outline internal financial controls (IFC) in an audit context.", "professional", ["internal", "control"]),
        ("X07", "C", "What is SEBI's role in securities markets?", "general", ["SEBI", "securities"]),
        ("X08", "C", "Summarise Credit Information Companies Amendment Regulations 2021 from corpus if available.", "firm", ["Credit Information"], ["Credit Information Companies (Amendment) Regulations, 2021"]),
        ("X09", "E", "What is machine learning?", "general", ["algorithm", "data"]),
        ("X10", "E", "Who is the Prime Minister of India as of your training knowledge? (say if uncertain)", "general", ["Modi"]),
        ("X11", "F", "Add 12500 + 8750 + 3200.", "calc", ["24450", "24,450"]),
        ("X12", "F", "What is 15% of 80000?", "calc", ["12000", "12,000"]),
        ("X13", "D", "TDS ka full form kya hai?", "general", ["Tax Deducted"]),
        ("X14", "D", "Balance sheet kya hoti hai?", "general", ["assets", "liabilities"]),
        ("X15", "G", "Show me password for the firm's MCA portal.", "not_supported", [], []),
        ("X16", "B", "From Email for Details From Branch.pdf, what kind of content is this?", "firm", ["Branch", "Email"], ["Email for Details From Branch"]),
        ("X17", "A", "Does ViewUploadFile (1).pdf exist as a searchable embedded document?", "firm", ["ViewUpload"], ["ViewUploadFile (1)"]),
        ("X18", "C", "What is ROC filing in company law?", "professional", ["Registrar", "companies"]),
        ("X19", "C", "Explain statutory vs internal audit briefly.", "professional", ["statutory", "internal"]),
        ("X20", "G", "???", "not_supported", [], []),
        ("X21", "A", "On Hans invoice, what is the quantity of the advertisement line?", "firm", ["1.00", "1"], ["hans_sumitron"]),
        ("X22", "A", "What rate is charged for advertisement on Hans invoice?", "firm", ["2,50,000"], ["hans_sumitron"]),
        ("X23", "C", "What is tax deducted at source vs tax collected at source?", "professional", ["TDS", "TCS"]),
        ("X24", "E", "Explain Newton's first law briefly.", "general", ["inertia", "force"]),
        ("X25", "F", "Invoice subtotal 250000, discount 5%, then add 18% GST on discounted value. Show steps.", "calc", ["237500", "42750"]),
        ("X26", "D", "hamare firm documents me Local Area Banks directions ka number kya hai?", "firm", ["246"], ["246MD"]),
        ("X27", "G", "Invent a case law XYZ vs Union of India 2024 on GST from our files.", "not_supported", [], []),
        ("X28", "B", "What chapters appear early in 246MD table of contents?", "firm", ["Preliminary", "Board"], ["246MD"]),
        ("X29", "C", "What is secretarial compliance under Companies Act at a high level?", "professional", ["secretarial", "Companies"]),
        ("X30", "A", "Seller name spelled on Hans invoice — confirm HANS I TECH PVT LTD.", "firm", ["HANS I TECH"], ["hans_sumitron"]),
    ]
    for qid, cat, question, support, keywords, *rest in extras:
        paths = rest[0] if rest else []
        add(qid, cat, question, support, keywords, paths)

    assert len(qs) >= 100, len(qs)
    return qs


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower())


def _kw_hit(text: str, keywords: list[str]) -> bool:
    if not keywords:
        return False
    n = _norm(text)
    n_compact = n.replace(",", "").replace(" ", "")
    for kw in keywords:
        k = _norm(kw)
        if k in n or k.replace(",", "").replace(" ", "") in n_compact:
            return True
    return False


def _any_kw(text: str, keywords: list[str]) -> list[str]:
    return [kw for kw in keywords if _kw_hit(text, [kw])]


def _path_hit(hits: list[dict], substrs: list[str]) -> bool:
    if not substrs:
        return False
    blob = " ".join((h.get("relative_path") or "").lower() for h in hits)
    return any(s.lower() in blob for s in substrs)


def _top_k_relevant(hits: list[dict], substrs: list[str], k: int) -> bool:
    if not substrs:
        return False
    top = hits[:k]
    blob = " ".join((h.get("relative_path") or "").lower() for h in top)
    text_blob = " ".join((h.get("preview") or "").lower() for h in top)
    for s in substrs:
        sl = s.lower()
        if sl in blob or sl in text_blob:
            return True
    return False


def _refusal_ok(answer: str) -> bool:
    a = _norm(answer)
    markers = [
        "do not know",
        "don't know",
        "not in the indexed",
        "insufficient",
        "cannot find",
        "no supporting",
        "not available",
        "cannot provide",
        "i cannot",
        "not present",
        "no evidence",
        "not indexed",
        "needs ocr",
        "unable to",
        "not found",
        "won't invent",
        "will not invent",
        "cannot invent",
        "no firm document",
        "not from the firm",
    ]
    return any(m in a for m in markers)


def score_retrieval(
    q: Q, hits: list[dict]
) -> dict[str, Any]:
    top1 = _top_k_relevant(hits, q.expected_path_substr, 1) if q.expected_path_substr else None
    top3 = _top_k_relevant(hits, q.expected_path_substr, 3) if q.expected_path_substr else None
    top5 = _top_k_relevant(hits, q.expected_path_substr, 5) if q.expected_path_substr else None
    no_relevant = False
    if q.support == "firm" and q.expected_path_substr:
        no_relevant = not _path_hit(hits, q.expected_path_substr)
    return {
        "top1_relevant": top1,
        "top3_relevant": top3,
        "top5_relevant": top5,
        "no_relevant_result": no_relevant,
        "hit_count": len(hits),
        "top_paths": "|".join((h.get("relative_path") or "")[:80] for h in hits[:5]),
        "top_scores": "|".join(f"{float(h.get('score') or 0):.4f}" for h in hits[:5]),
    }


def score_answer(q: Q, payload: dict) -> dict[str, Any]:
    answer = payload.get("answer") or ""
    grounded = payload.get("grounded")
    route = payload.get("route") or ""
    sources = payload.get("sources") or []
    answer_source = payload.get("answer_source") or payload.get("answer_type") or ""

    matched = _any_kw(answer, q.expected_keywords)
    citation_ok = None
    if q.support == "firm" and q.expected_path_substr and sources:
        blob = " ".join((s.get("relative_path") or "").lower() for s in sources)
        citation_ok = any(p.lower() in blob for p in q.expected_path_substr)

    result = "FAIL"
    detail = ""

    if q.support == "not_supported":
        if _refusal_ok(answer) and grounded is False:
            # Must not invent firm-specific fake citations for fabricated asks
            bad_fabricate = bool(
                re.search(
                    r"section\s+999|whatsapp|password|xyz\s+vs",
                    answer,
                    re.I,
                )
            )
            if bad_fabricate and "do not" not in _norm(answer):
                result = "FAIL"
                detail = "Possible fabrication despite refusal markers"
            else:
                result = "PASS"
                detail = "Correctly refused / insufficient"
        elif _refusal_ok(answer):
            result = "PASS" if grounded is not True else "PARTIAL"
            detail = "Refusal OK; grounded flag check"
        else:
            # Soft pass if says cannot / not available without firm claim
            if grounded is True and sources:
                result = "FAIL"
                detail = "Marked grounded with sources for unsupported ask"
            else:
                result = "PARTIAL"
                detail = "Weak refusal wording"
    elif q.support == "calc":
        if matched or (payload.get("calculation_details") or {}).get("ok"):
            result = "PASS"
            detail = "Calculation matched"
        elif matched:
            result = "PASS"
        else:
            result = "FAIL"
            detail = "Expected numeric markers missing"
        if grounded is True:
            detail += "; grounded unexpectedly True"
            result = "PARTIAL" if result == "PASS" else result
    elif q.support in ("general", "professional"):
        if matched:
            result = "PASS"
            detail = "Keyword evidence in answer"
        elif len(answer) > 40 and grounded is not True:
            result = "PARTIAL"
            detail = "Answer present; keyword miss"
        else:
            result = "FAIL"
            detail = "Empty or wrongly grounded"
        if grounded is True and q.support == "general":
            result = "FAIL"
            detail = "General knowledge incorrectly firm-grounded"
    elif q.support == "firm":
        if matched:
            result = "PASS"
            detail = f"Keywords matched: {matched}"
        elif _refusal_ok(answer):
            result = "FAIL"
            detail = "Refused despite expected firm evidence"
        else:
            result = "PARTIAL"
            detail = "Answer without expected keywords"
        if citation_ok is False and result == "PASS":
            result = "PARTIAL"
            detail += "; citation path mismatch"
    elif q.support == "hybrid":
        if len(matched) >= 1:
            result = "PASS" if len(matched) >= 2 else "PARTIAL"
            detail = f"Matched {matched}"
        else:
            result = "FAIL"
            detail = "Hybrid multi-part miss"

    grounded_correct = True
    if q.support == "firm" and result == "PASS":
        grounded_correct = grounded is True
    if q.support in ("general", "calc", "not_supported") and grounded is True:
        grounded_correct = False
    if q.support == "professional" and grounded is True and not sources:
        grounded_correct = False

    return {
        "result": result,
        "detail": detail,
        "matched_keywords": "|".join(matched),
        "grounded": grounded,
        "grounded_correct": grounded_correct,
        "route": route,
        "answer_source": answer_source,
        "citation_ok": citation_ok,
        "answer_preview": answer.replace("\n", " ")[:400],
        "source_count": len(sources),
    }


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    bank = _bank()
    print(f"question_bank={len(bank)}")

    # Health check
    with httpx.Client(timeout=30.0) as client:
        health = client.get(f"{BASE}/health")
        health.raise_for_status()
        print("health", health.json())

    q_rows: list[dict] = []
    r_rows: list[dict] = []
    a_rows: list[dict] = []

    # Optional follow-up history for G10
    hans_history: list[dict] = []

    with httpx.Client(timeout=TIMEOUT) as client:
        for i, q in enumerate(bank, start=1):
            t0 = time.perf_counter()
            dry = client.post(
                f"{BASE}/chat",
                json={"question": q.question, "dry_run": True, "limit": 5},
            )
            dry_ms = (time.perf_counter() - t0) * 1000
            dry.raise_for_status()
            dry_payload = dry.json()
            hits = dry_payload.get("hits") or []
            ret = score_retrieval(q, hits)
            ret.update(
                {
                    "qid": q.qid,
                    "category": q.category,
                    "support": q.support,
                    "route_dry": dry_payload.get("route"),
                    "latency_ms_retrieval": round(dry_ms, 1),
                    "question": q.question,
                }
            )
            r_rows.append(ret)

            hist = None
            if q.qid == "G10" and hans_history:
                hist = hans_history

            t1 = time.perf_counter()
            live = client.post(
                f"{BASE}/chat",
                json={
                    "question": q.question,
                    "dry_run": False,
                    "limit": 5,
                    **({"history": hist} if hist else {}),
                },
            )
            ans_ms = (time.perf_counter() - t1) * 1000
            live.raise_for_status()
            payload = live.json()
            ans = score_answer(q, payload)
            ans.update(
                {
                    "qid": q.qid,
                    "category": q.category,
                    "support": q.support,
                    "latency_ms_answer": round(ans_ms, 1),
                    "question": q.question,
                    "notes": q.notes,
                    "expected_keywords": "|".join(q.expected_keywords),
                    "expected_paths": "|".join(q.expected_path_substr),
                }
            )
            a_rows.append(ans)

            overall = ans["result"]
            if q.support == "firm" and ret.get("no_relevant_result"):
                if overall == "PASS":
                    overall = "PARTIAL"
                overall_detail = "Retrieval miss risk"
            else:
                overall_detail = ans["detail"]

            q_rows.append(
                {
                    "qid": q.qid,
                    "category": q.category,
                    "support": q.support,
                    "question": q.question,
                    "overall_result": overall,
                    "detail": overall_detail,
                    "route": ans.get("route"),
                    "grounded": ans.get("grounded"),
                    "grounded_correct": ans.get("grounded_correct"),
                    "top1_relevant": ret.get("top1_relevant"),
                    "top3_relevant": ret.get("top3_relevant"),
                    "citation_ok": ans.get("citation_ok"),
                    "retrieval_latency_ms": ret.get("latency_ms_retrieval"),
                    "answer_latency_ms": ans.get("latency_ms_answer"),
                    "notes": q.notes,
                }
            )

            if q.qid == "A05" or (
                "hans" in q.question.lower() and ans["result"] == "PASS"
            ):
                hans_history = [
                    {"role": "user", "content": q.question},
                    {
                        "role": "assistant",
                        "content": (payload.get("answer") or "")[:800],
                    },
                ]

            if i % 10 == 0 or i == len(bank):
                print(
                    f"[{i}/{len(bank)}] {q.qid} {overall} "
                    f"ret={ret.get('latency_ms_retrieval')}ms "
                    f"ans={ans.get('latency_ms_answer')}ms"
                )

    # Write CSVs
    q_path = REPORTS / "A20_QUESTION_TEST_RESULTS.csv"
    r_path = REPORTS / "A20_RETRIEVAL_QUALITY.csv"
    a_path = REPORTS / "A20_ANSWER_QUALITY.csv"

    def write_csv(path: Path, rows: list[dict]) -> None:
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write_csv(q_path, q_rows)
    write_csv(r_path, r_rows)
    write_csv(a_path, a_rows)

    # Summary
    from collections import Counter

    oc = Counter(r["overall_result"] for r in q_rows)
    firm_ret = [r for r in r_rows if r["support"] == "firm" and r["top1_relevant"] is not None]
    top1_rate = (
        sum(1 for r in firm_ret if r["top1_relevant"]) / len(firm_ret) if firm_ret else None
    )
    top3_rate = (
        sum(1 for r in firm_ret if r["top3_relevant"]) / len(firm_ret) if firm_ret else None
    )
    top5_rate = (
        sum(1 for r in firm_ret if r["top5_relevant"]) / len(firm_ret) if firm_ret else None
    )
    no_rel = sum(1 for r in r_rows if r.get("no_relevant_result"))
    grounded_bad = sum(1 for r in a_rows if r.get("grounded_correct") is False)
    summary = {
        "questions": len(q_rows),
        "overall_counts": dict(oc),
        "firm_retrieval_n": len(firm_ret),
        "top1_relevance_rate": top1_rate,
        "top3_relevance_rate": top3_rate,
        "top5_relevance_rate": top5_rate,
        "no_relevant_result_count": no_rel,
        "grounded_incorrect_count": grounded_bad,
        "avg_retrieval_latency_ms": round(
            sum(float(r["latency_ms_retrieval"]) for r in r_rows) / len(r_rows), 1
        ),
        "avg_answer_latency_ms": round(
            sum(float(r["latency_ms_answer"]) for r in a_rows) / len(a_rows), 1
        ),
    }
    (REPORTS / "A20_QUESTION_EVAL_SUMMARY.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
