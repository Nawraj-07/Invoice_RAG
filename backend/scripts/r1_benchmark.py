"""Run the 10 Round-1 improvement benchmark questions against local /chat."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

import os

BASE = os.environ.get(
    "CA_AGENT_BASE",
    os.environ.get("INVOICE_RAG_BASE", "http://127.0.0.1:8001"),
)
REPORTS = Path(__file__).resolve().parents[2] / "reports"

# Same 10 Round-1 scenarios described in the improvement brief.
QUESTIONS = [
    (
        "Q1",
        "Client books show an expense discrepancy / possible misclassification. "
        "What accounting treatment, supporting documents and audit evidence should "
        "we examine? Prefer firm documents and cite pages only when relevant.",
    ),
    (
        "Q2",
        "Explain audit evidence and how procedures map to assertions "
        "(existence, completeness, accuracy, valuation, rights and obligations, cut-off).",
    ),
    (
        "Q3",
        "What are the conditions for claiming Input Tax Credit (ITC) under GST, "
        "including Section 16, Rule 36/37, Section 17(5), time limits, GSTR-2B "
        "reconciliation and the 180-day payment condition?",
    ),
    (
        "Q4",
        "When is Income-tax tax audit applicable, and how does Section 44AD "
        "presumptive taxation interact with Section 44AB for FY 2024-25 / AY 2025-26?",
    ),
    (
        "Q5",
        "How is the first statutory auditor of a company appointed under "
        "Section 139(6)? Include Board vs members route, consent/eligibility and filing.",
    ),
    (
        "Q6",
        "For a banking / branch audit, what procedures apply to bank reconciliation, "
        "inter-branch entries, suspense accounts, nostro accounts and outstanding entries? "
        "Cite firm guidance pages when available.",
    ),
    (
        "Q7",
        "Explain Section 450 of the CGST Act and its penalty.",
    ),
    (
        "Q8",
        "Calculate GST at 18% on 50000. State assumptions for intra-state vs inter-state.",
    ),
    (
        "Q9",
        "Give general business recommendations to improve working capital and cash flow "
        "for a mid-size trading firm.",
    ),
    (
        "Q10",
        "GST ITC claim karne se pehle kaunse red flags check karna chahiye? "
        "Invoice, goods receipt, GSTR-2B, supplier reporting, payment, blocked credit "
        "aur time limit samjhao — suspicion vs proven non-compliance clearly batao.",
    ),
]


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = []
    with httpx.Client(timeout=180.0) as client:
        health = client.get(f"{BASE}/health")
        health.raise_for_status()
        for qid, question in QUESTIONS:
            t0 = time.perf_counter()
            resp = client.post(
                f"{BASE}/chat",
                json={
                    "question": question,
                    "dry_run": False,
                    "limit": 5,
                    "debug": True,
                },
            )
            ms = (time.perf_counter() - t0) * 1000
            resp.raise_for_status()
            data = resp.json()
            row = {
                "qid": qid,
                "question": question,
                "latency_ms": round(ms, 1),
                "route": data.get("route"),
                "answer_source": data.get("answer_source"),
                "grounded": data.get("grounded"),
                "warnings": data.get("warnings"),
                "sources": data.get("sources"),
                "answer": data.get("answer"),
                "debug": data.get("debug"),
            }
            out.append(row)
            snippet = (row["answer"] or "")[:140].replace("\n", " ")
            print(
                f"{qid} route={row['route']} src={row['answer_source']} "
                f"grounded={row['grounded']} {ms:.0f}ms :: {snippet}"
            )
    for name in (
        "R1_BENCHMARK_AFTER.json",
        "R3_BENCHMARK_AFTER.json",
        "R4_BENCHMARK_AFTER.json",
        "R5_BENCHMARK_AFTER.json",
    ):
        path = REPORTS / name
        path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print("wrote", path)


if __name__ == "__main__":
    main()
