"""Offline D6 retrieval fusion benchmark (no Qdrant/LLM).

Compares first-wins merge vs RRF on synthetic ranked lists using D5-style
path-substr relevance labels. Does not invent live corpus metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.evaluation.metrics import hit_at_k, mrr
from app.ingest.retrieve import _merge_hits, reciprocal_rank_fusion

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evaluation_results" / "d6_offline_bench"


def _case(name: str, dense: list[dict], fts: list[dict], relevant: list[str]) -> dict:
    merge = _merge_hits(dense, fts)
    rrf = reciprocal_rank_fusion([dense, fts])
    merge_paths = [h["relative_path"] for h in merge]
    rrf_paths = [h["relative_path"] for h in rrf]
    return {
        "name": name,
        "relevant": relevant,
        "merge": {
            "hit@1": hit_at_k(merge_paths, relevant, 1),
            "hit@3": hit_at_k(merge_paths, relevant, 3),
            "mrr": mrr(merge_paths, relevant),
            "top3": merge_paths[:3],
        },
        "rrf": {
            "hit@1": hit_at_k(rrf_paths, relevant, 1),
            "hit@3": hit_at_k(rrf_paths, relevant, 3),
            "mrr": mrr(rrf_paths, relevant),
            "top3": rrf_paths[:3],
        },
    }


def main() -> None:
    cases = []
    # Hans invoice: dense ranks wrong ITR high; FTS ranks invoice high.
    cases.append(
        _case(
            "hans_invoice_amount",
            [
                {"chunk_id": 1, "score": 0.55, "base_score": 0.55, "relative_path": "itr/amount.pdf"},
                {"chunk_id": 2, "score": 0.50, "base_score": 0.50, "relative_path": "other.pdf"},
                {"chunk_id": 3, "score": 0.41, "base_score": 0.41, "relative_path": "sample_bot_hans_sumitron.pdf"},
            ],
            [
                {"chunk_id": 3, "score": 0.80, "base_score": 0.80, "relative_path": "sample_bot_hans_sumitron.pdf"},
                {"chunk_id": 4, "score": 0.60, "base_score": 0.60, "relative_path": "sample_dl_format_hans_sumitron.pdf"},
                {"chunk_id": 1, "score": 0.30, "base_score": 0.30, "relative_path": "itr/amount.pdf"},
            ],
            ["hans_sumitron"],
        )
    )
    # Section/rule keyword: FTS finds statute; dense finds guidance note first.
    cases.append(
        _case(
            "section16_itc",
            [
                {"chunk_id": 10, "score": 0.62, "base_score": 0.62, "relative_path": "Guidance Note Audit of Banks.pdf"},
                {"chunk_id": 11, "score": 0.50, "base_score": 0.50, "relative_path": "Audit_Tax/CGST_Act_section16.pdf"},
            ],
            [
                {"chunk_id": 11, "score": 0.88, "base_score": 0.88, "relative_path": "Audit_Tax/CGST_Act_section16.pdf"},
                {"chunk_id": 12, "score": 0.70, "base_score": 0.70, "relative_path": "GST/Rule36.pdf"},
            ],
            ["CGST_Act_section16", "Rule36", "Audit_Tax"],
        )
    )
    # Both empty FTS — RRF equals dense
    cases.append(
        _case(
            "fts_empty",
            [
                {"chunk_id": 20, "score": 0.7, "base_score": 0.7, "relative_path": "good.pdf"},
                {"chunk_id": 21, "score": 0.6, "base_score": 0.6, "relative_path": "other.pdf"},
            ],
            [],
            ["good.pdf"],
        )
    )

    summary = {"cases": cases, "note": "Synthetic offline fusion bench — not live corpus."}
    for key in ("merge", "rrf"):
        h1 = sum(c[key]["hit@1"] for c in cases) / len(cases)
        h3 = sum(c[key]["hit@3"] for c in cases) / len(cases)
        m = sum(c[key]["mrr"] for c in cases) / len(cases)
        summary[f"{key}_avg"] = {"hit@1": round(h1, 4), "hit@3": round(h3, 4), "mrr": round(m, 4)}

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "fusion_bench.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["merge_avg"], indent=2))
    print(json.dumps(summary["rrf_avg"], indent=2))
    print(f"wrote {OUT / 'fusion_bench.json'}")


if __name__ == "__main__":
    main()
