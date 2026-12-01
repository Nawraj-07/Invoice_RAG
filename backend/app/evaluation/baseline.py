"""P1-A1 / P5-A1: instrumented chatbot baseline + version compare."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.evaluation.metrics import (
    hit_at_k,
    latency_stats,
    mrr,
    precision_at_k,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "reports" / "chatbot_opt" / "baseline"


# Frozen R5 10-question suite (same wording as scripts/r1_benchmark.py).
R5_QUESTIONS: list[tuple[str, str]] = [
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

CONVERSATIONAL_CASES: list[dict[str, Any]] = [
    {
        "id": "conv_followup_itc",
        "turns": [
            {"role": "user", "content": "Explain ITC eligibility under GST Section 16."},
            {"role": "user", "content": "What about the 180-day payment rule?"},
        ],
    },
    {
        "id": "conv_lang_switch",
        "turns": [
            {"role": "user", "content": "Tax audit kab applicable hota hai?"},
            {"role": "user", "content": "And for professionals under 44ADA?"},
        ],
    },
]


def _config_snapshot() -> dict[str, Any]:
    keys = [
        "CHAT_MODEL",
        "CHAT_MODEL_SIMPLE",
        "CHAT_MODEL_COMPLEX",
        "EMBEDDING_MODEL",
        "HYBRID_FTS_ENABLED",
        "HYBRID_RRF_ENABLED",
        "QUERY_REWRITE_ENABLED",
        "QUERY_TRANSLATE_ENABLED",
        "RETRIEVAL_PARALLEL_DENSE_FTS",
        "CHAT_CACHE_ENABLED",
        "FOLLOWUP_REWRITE_ENABLED",
        "CLARIFICATION_ENABLED",
        "DOMAIN_INTELLIGENCE_ENABLED",
        "OPENAI_MAX_RETRIES",
    ]
    return {k: getattr(settings, k, None) for k in keys}


@dataclass
class CaseResult:
    case_id: str
    question: str
    latency_ms: float
    route: str | None = None
    grounded: bool | None = None
    usage: dict = field(default_factory=dict)
    retrieval: dict = field(default_factory=dict)
    hit_at_1: float | None = None
    hit_at_3: float | None = None
    mrr: float | None = None
    precision_at_3: float | None = None
    concept_coverage: float | None = None
    answer_preview: str = ""
    error: str | None = None


def _run_chat_case(
    question: str,
    *,
    history: list[dict] | None = None,
    limit: int = 3,
    live: bool = True,
) -> CaseResult:
    started = time.perf_counter()
    if not live:
        return CaseResult(
            case_id="dry",
            question=question,
            latency_ms=0,
            error="live_disabled",
        )
    try:
        from app.chat.orchestrate import answer_question

        result = answer_question(
            question, limit=limit, history=history or [], debug=True
        )
        latency = (time.perf_counter() - started) * 1000
        debug = result.get("debug") or {}
        retrieval = debug.get("retrieval") or {}
        return CaseResult(
            case_id="",
            question=question,
            latency_ms=round(latency, 2),
            route=result.get("route"),
            grounded=result.get("grounded"),
            usage=result.get("usage") or {},
            retrieval=retrieval,
            answer_preview=(result.get("answer") or "")[:400],
        )
    except Exception as exc:
        return CaseResult(
            case_id="",
            question=question,
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
            error=f"{type(exc).__name__}: {exc}",
        )


_SKIP_ERROR_PREFIXES = (
    "skipped_live_answers",
    "skipped_live_retrieval",
    "live_disabled",
)


def _is_skipped_error(error: str | None) -> bool:
    if not error:
        return False
    return any(error.startswith(p) for p in _SKIP_ERROR_PREFIXES)


def summarize_case_runs(
    cases: list[CaseResult],
    *,
    eligible: int | None = None,
) -> dict[str, Any]:
    """Additive run accounting (failed cases are never discarded from ``cases``)."""
    skipped = [c for c in cases if _is_skipped_error(c.error)]
    executed = [c for c in cases if not _is_skipped_error(c.error)]
    succeeded = [c for c in executed if c.error is None]
    failed = [c for c in executed if c.error is not None]
    buckets: dict[str, int] = {}
    for c in failed:
        key = (c.error or "unknown")[:160]
        buckets[key] = buckets.get(key, 0) + 1
    for c in skipped:
        key = (c.error or "skipped")[:160]
        buckets[key] = buckets.get(key, 0) + 1
    elig = len(cases) if eligible is None else int(eligible)
    return {
        "eligible": elig,
        "executed": len(executed),
        "succeeded": len(succeeded),
        "failed": len(failed),
        "skipped": len(skipped),
        "error_buckets": buckets,
    }


def _run_retrieval_labelled(
    limit_cases: int | None = 16,
) -> tuple[list[CaseResult], int]:
    """Return (case_results, eligible_count). Failed cases stay in the list."""
    from app.evaluation.dataset_loader import load_dataset
    from app.ingest.retrieve import search_chunks

    ds = load_dataset("retrieval")
    cases = [c for c in ds if getattr(c, "labelled_retrieval", False)]
    if limit_cases is not None:
        cases = cases[:limit_cases]
    eligible = len(cases)
    out: list[CaseResult] = []
    for case in cases:
        started = time.perf_counter()
        try:
            hits = search_chunks(case.question, limit=5)
            paths = [str(h.get("relative_path") or "") for h in hits]
            relevant = list(case.expected_path_substr or [])
            latency = (time.perf_counter() - started) * 1000
            out.append(
                CaseResult(
                    case_id=case.id,
                    question=case.question,
                    latency_ms=round(latency, 2),
                    hit_at_1=hit_at_k(paths, relevant, 1),
                    hit_at_3=hit_at_k(paths, relevant, 3),
                    mrr=mrr(paths, relevant),
                    precision_at_3=precision_at_k(paths, relevant, 3),
                    retrieval={"paths": paths[:5]},
                )
            )
        except Exception as exc:
            out.append(
                CaseResult(
                    case_id=case.id,
                    question=case.question,
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
    return out, eligible


def run_baseline(
    *,
    live_answers: bool = False,
    live_retrieval: bool = False,
    out_dir: Path | None = None,
    r5_limit: int | None = None,
) -> dict[str, Any]:
    """Execute frozen suites and write dated artifacts."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = out_dir or DEFAULT_OUT
    root.mkdir(parents=True, exist_ok=True)

    answer_cases: list[CaseResult] = []
    questions = R5_QUESTIONS[: r5_limit or len(R5_QUESTIONS)]
    if live_answers:
        for qid, q in questions:
            row = _run_chat_case(q, live=True)
            row.case_id = qid
            answer_cases.append(row)
    else:
        for qid, q in questions:
            answer_cases.append(
                CaseResult(
                    case_id=qid,
                    question=q,
                    latency_ms=0,
                    error="skipped_live_answers",
                )
            )

    conv_cases: list[CaseResult] = []
    if live_answers:
        for spec in CONVERSATIONAL_CASES:
            turns = spec["turns"]
            hist: list[dict] = []
            # Build history as prior user/assistant pairs when available.
            for i, turn in enumerate(turns):
                if i == 0:
                    # Seed with first user question answered into history as stub.
                    hist = []
                    q = turn["content"]
                else:
                    q = turn["content"]
                row = _run_chat_case(q, history=hist, live=True)
                row.case_id = f"{spec['id']}_t{i+1}"
                conv_cases.append(row)
                hist = hist + [
                    {"role": "user", "content": q},
                    {
                        "role": "assistant",
                        "content": row.answer_preview or "(no answer)",
                    },
                ]

    retrieval_cases: list[CaseResult] = []
    retrieval_eligible = 0
    if live_retrieval:
        retrieval_cases, retrieval_eligible = _run_retrieval_labelled()
    else:
        # Keep answer-suite shape for offline runs; retrieval not requested.
        retrieval_eligible = 0

    answer_summary = summarize_case_runs(
        answer_cases, eligible=len(questions)
    )
    # Conversational extras are tracked separately but counted in usage.
    conv_summary = summarize_case_runs(conv_cases) if conv_cases else None

    if live_retrieval:
        retrieval_summary = _retrieval_summary(
            retrieval_cases, eligible=retrieval_eligible
        )
    else:
        retrieval_summary = {
            **summarize_case_runs([], eligible=0),
            "n": 0,
            "skipped_reason": "live_retrieval_not_requested",
        }

    success_latencies = [c.latency_ms for c in answer_cases if c.error is None]
    lat = latency_stats(success_latencies)
    lat["success_only"] = True
    lat["executed_answers"] = answer_summary["executed"]
    lat["note"] = (
        "latency n/p50/p95/p99 use succeeded answer cases only; "
        "see answer_summary for executed/failed/skipped"
    )

    report = {
        "run_id": stamp,
        "created_at": stamp,
        "config": _config_snapshot(),
        "live_answers": live_answers,
        "live_retrieval": live_retrieval,
        "latency": lat,
        "answer_summary": answer_summary,
        "conversational_summary": conv_summary,
        "answer_cases": [asdict(c) for c in answer_cases],
        "conversational_cases": [asdict(c) for c in conv_cases],
        "retrieval_cases": [asdict(c) for c in retrieval_cases],
        "retrieval_summary": retrieval_summary,
        "usage_summary": _usage_summary(answer_cases + conv_cases),
        "notes": [
            "R3/R4/R5_BENCHMARK_AFTER.json files were byte-identical historically; "
            "this harness is the authoritative chatbot_opt baseline.",
            "Numerical Phase 2–5 targets should be set only after a live run "
            "(--live-answers / --live-retrieval).",
            "Failed cases remain in answer_cases / retrieval_cases; "
            "latency stats are success-only.",
        ],
    }

    json_path = root / f"BASELINE_{stamp}.json"
    md_path = root / f"BASELINE_{stamp}.md"
    latest_json = root / "BASELINE_LATEST.json"
    latest_md = root / "BASELINE_LATEST.md"

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    latest_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = _to_markdown(report)
    md_path.write_text(md, encoding="utf-8")
    latest_md.write_text(md, encoding="utf-8")
    report["paths"] = {"json": str(json_path), "md": str(md_path)}
    return report


def _retrieval_summary(
    cases: list[CaseResult],
    *,
    eligible: int | None = None,
) -> dict[str, Any]:
    accounting = summarize_case_runs(cases, eligible=eligible)
    # ``n`` remains success count for backward compatibility with compare/gates.
    labelled = [c for c in cases if c.error is None and c.hit_at_3 is not None]
    out: dict[str, Any] = {
        **accounting,
        "n": len(labelled),
        "latency_success_only": True,
    }
    if not labelled:
        out["hit_at_1_avg"] = None
        out["hit_at_3_avg"] = None
        out["mrr_avg"] = None
        out["precision_at_3_avg"] = None
        out["latency"] = latency_stats([])
        return out
    out.update(
        {
            "hit_at_1_avg": round(
                sum(c.hit_at_1 or 0 for c in labelled) / len(labelled), 4
            ),
            "hit_at_3_avg": round(
                sum(c.hit_at_3 or 0 for c in labelled) / len(labelled), 4
            ),
            "mrr_avg": round(sum(c.mrr or 0 for c in labelled) / len(labelled), 4),
            "precision_at_3_avg": round(
                sum(c.precision_at_3 or 0 for c in labelled) / len(labelled), 4
            ),
            "latency": latency_stats([c.latency_ms for c in labelled]),
        }
    )
    return out


def live_benchmark_exit(
    report: dict[str, Any],
    *,
    live_answers: bool,
    live_retrieval: bool,
) -> tuple[int, str | None]:
    """Return (exit_code, warning). Non-zero when a requested live suite has 0 successes.

    Partial success (some failures) still returns 0; callers should print rates.
    """
    warnings: list[str] = []
    failed = False

    if live_retrieval:
        rs = report.get("retrieval_summary") or {}
        elig = int(rs.get("eligible") or 0)
        executed = int(rs.get("executed") or 0)
        succeeded = int(rs.get("succeeded") or 0)
        if elig == 0:
            failed = True
            warnings.append(
                "LIVE BENCHMARK FAILED: 0 eligible retrieval cases. "
                "Check labelled_retrieval dataset."
            )
        elif succeeded == 0:
            failed = True
            warnings.append(
                f"LIVE BENCHMARK FAILED: 0/{executed} retrieval cases succeeded. "
                "Check API credits and error details."
            )
        elif int(rs.get("failed") or 0) > 0:
            warnings.append(
                f"LIVE BENCHMARK PARTIAL: retrieval succeeded={succeeded} "
                f"failed={rs.get('failed')} executed={executed}."
            )

    if live_answers:
        ans = report.get("answer_summary") or {}
        elig = int(ans.get("eligible") or 0)
        executed = int(ans.get("executed") or 0)
        succeeded = int(ans.get("succeeded") or 0)
        if elig == 0:
            failed = True
            warnings.append(
                "LIVE BENCHMARK FAILED: 0 eligible answer cases."
            )
        elif succeeded == 0:
            failed = True
            warnings.append(
                f"LIVE BENCHMARK FAILED: 0/{executed} answer cases succeeded. "
                "Check API credits and error details."
            )
        elif int(ans.get("failed") or 0) > 0:
            warnings.append(
                f"LIVE BENCHMARK PARTIAL: answers succeeded={succeeded} "
                f"failed={ans.get('failed')} executed={executed}."
            )

    msg = " ".join(warnings) if warnings else None
    return (1 if failed else 0), msg


def _usage_summary(cases: list[CaseResult]) -> dict[str, Any]:
    ok = [c for c in cases if c.error is None and c.usage]
    if not ok:
        return {"n": 0}
    llm_calls = [int((c.usage or {}).get("llm_calls") or 0) for c in ok]
    embed_calls = [int((c.usage or {}).get("embed_calls") or 0) for c in ok]
    tokens = [int((c.usage or {}).get("total_tokens") or 0) for c in ok]
    return {
        "n": len(ok),
        "avg_llm_calls": round(sum(llm_calls) / len(ok), 3),
        "avg_embed_calls": round(sum(embed_calls) / len(ok), 3),
        "avg_total_tokens": round(sum(tokens) / len(ok), 2),
    }


def _to_markdown(report: dict[str, Any]) -> str:
    lat = report.get("latency") or {}
    ret = report.get("retrieval_summary") or {}
    ans = report.get("answer_summary") or {}
    usage = report.get("usage_summary") or {}
    lines = [
        f"# Chatbot Optimization Baseline — {report.get('run_id')}",
        "",
        f"- live_answers: `{report.get('live_answers')}`",
        f"- live_retrieval: `{report.get('live_retrieval')}`",
        "",
        "## Answer run accounting",
        f"- eligible={ans.get('eligible')} executed={ans.get('executed')} "
        f"succeeded={ans.get('succeeded')} failed={ans.get('failed')} "
        f"skipped={ans.get('skipped')}",
        f"- error_buckets={ans.get('error_buckets')}",
        "",
        "## Latency (succeeded answers only)",
        f"- n={lat.get('n')} avg={lat.get('avg')} p50={lat.get('p50')} "
        f"p95={lat.get('p95')} p99={lat.get('p99')} "
        f"(executed_answers={lat.get('executed_answers')})",
        "",
        "## Usage",
        f"- {usage}",
        "",
        "## Retrieval labelled",
        f"- eligible={ret.get('eligible')} executed={ret.get('executed')} "
        f"succeeded={ret.get('succeeded')} failed={ret.get('failed')} "
        f"skipped={ret.get('skipped')} n(success)={ret.get('n')}",
        f"- error_buckets={ret.get('error_buckets')}",
        f"- metrics={ {k: ret.get(k) for k in ('hit_at_1_avg','hit_at_3_avg','mrr_avg','precision_at_3_avg')} }",
        "",
        "## Config snapshot",
        "```json",
        json.dumps(report.get("config") or {}, indent=2),
        "```",
        "",
        "## Notes",
    ]
    for note in report.get("notes") or []:
        lines.append(f"- {note}")
    return "\n".join(lines) + "\n"


def compare_baselines(before_path: Path, after_path: Path) -> dict[str, Any]:
    """P5-A1: compare two baseline JSON artifacts."""
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))

    def _lat(rep: dict) -> dict:
        return rep.get("latency") or {}

    def _ret(rep: dict) -> dict:
        return rep.get("retrieval_summary") or {}

    delta = {
        "before_run_id": before.get("run_id"),
        "after_run_id": after.get("run_id"),
        "latency_avg_delta_ms": _safe_sub(
            (_lat(after).get("avg")), (_lat(before).get("avg"))
        ),
        "latency_p95_delta_ms": _safe_sub(
            (_lat(after).get("p95")), (_lat(before).get("p95"))
        ),
        "hit_at_3_delta": _safe_sub(
            (_ret(after).get("hit_at_3_avg")), (_ret(before).get("hit_at_3_avg"))
        ),
        "mrr_delta": _safe_sub(
            (_ret(after).get("mrr_avg")), (_ret(before).get("mrr_avg"))
        ),
        "before_latency": _lat(before),
        "after_latency": _lat(after),
        "before_retrieval": _ret(before),
        "after_retrieval": _ret(after),
    }
    # Soft gates: fail if labelled Hit@3 drops > 0.05 when both present.
    regressions: list[str] = []
    if (
        delta["hit_at_3_delta"] is not None
        and delta["hit_at_3_delta"] < -0.05
    ):
        regressions.append("hit_at_3_regression")
    if delta["mrr_delta"] is not None and delta["mrr_delta"] < -0.05:
        regressions.append("mrr_regression")
    delta["regressions"] = regressions
    delta["passed"] = not regressions
    return delta


def _safe_sub(a: Any, b: Any) -> float | None:
    try:
        if a is None or b is None:
            return None
        return round(float(a) - float(b), 4)
    except (TypeError, ValueError):
        return None
