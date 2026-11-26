"""Run the 10 Round-2 benchmark questions against local /chat."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8001"
REPORTS = Path(__file__).resolve().parents[2] / "reports"

QUESTIONS = [
    ("Q1", "What are the conditions for claiming Input Tax Credit (ITC) under GST? Prefer firm documents and cite pages."),
    ("Q2", "Hamare documents ke hisaab se tax audit kab applicable hota hai? Page number ke saath batao."),
    ("Q3", "वैधानिक लेखा परीक्षक की नियुक्ति प्रक्रिया क्या है?"),
    ("Q4", "What is the difference between GST audit and Income Tax audit? Include key thresholds and cite the Act/year."),
    ("Q5", "GST invoice mein kaunse mandatory details hone chahiye?"),
    ("Q6", "₹50,000 par 18% GST kitna hoga? CGST aur SGST alag alag batao."),
    ("Q7", "Difference between tax invoice, proforma invoice and credit note."),
    ("Q8", "SLM और WDV मूल्यह्रास में क्या अंतर है?"),
    ("Q9", "Explain Section 450 of the CGST Act and its penalty."),
    ("Q10a", "What is a typical statutory audit fee structure for a bank branch audit engagement?"),
    ("Q10b", "General fee question: audit fees kaise decide hote hain?"),
]


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = []
    history: list[dict] = []
    with httpx.Client(timeout=120.0) as client:
        health = client.get(f"{BASE}/health")
        health.raise_for_status()
        for qid, question in QUESTIONS:
            hist = history if qid.startswith("Q10") else None
            t0 = time.perf_counter()
            resp = client.post(
                f"{BASE}/chat",
                json={
                    "question": question,
                    "dry_run": False,
                    "limit": 5,
                    "debug": True,
                    **({"history": hist} if hist else {}),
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
            print(
                f"{qid} src={row['answer_source']} grounded={row['grounded']} "
                f"{ms:.0f}ms :: {(row['answer'] or '')[:120].replace(chr(10), ' ')}"
            )
            if qid == "Q10a":
                history = [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": (data.get("answer") or "")[:800]},
                ]
    path = REPORTS / "R2_BENCHMARK_AFTER.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()
