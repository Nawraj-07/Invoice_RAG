"""Deterministic evaluation metrics (D5)."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any


def accuracy(correct: int, total: int) -> float | None:
    if total <= 0:
        return None
    return round(correct / total, 4)


def concept_coverage(answer: str, points: list[str]) -> float:
    """Fraction of expected answer points found as case-insensitive substrings."""
    if not points:
        return 1.0
    text = (answer or "").lower()
    hits = sum(1 for p in points if p and p.lower() in text)
    return round(hits / len(points), 4)


def rubric_from_coverage(coverage: float, *, uncertain_ok: bool = False) -> int:
    """Map concept coverage to 0–4 rubric (deterministic heuristic, not ground truth)."""
    if coverage >= 0.9:
        return 4
    if coverage >= 0.7:
        return 3
    if coverage >= 0.4:
        return 2
    if coverage > 0 or uncertain_ok:
        return 1
    return 0


def hit_at_k(ranked_paths: list[str], relevant_substr: list[str], k: int) -> float:
    if not relevant_substr:
        return float("nan")
    top = ranked_paths[:k]
    for path in top:
        pl = (path or "").lower()
        if any(s.lower() in pl for s in relevant_substr if s):
            return 1.0
    return 0.0


def mrr(ranked_paths: list[str], relevant_substr: list[str]) -> float:
    if not relevant_substr:
        return float("nan")
    for i, path in enumerate(ranked_paths, start=1):
        pl = (path or "").lower()
        if any(s.lower() in pl for s in relevant_substr if s):
            return 1.0 / i
    return 0.0


def precision_at_k(
    ranked_paths: list[str], relevant_substr: list[str], k: int
) -> float:
    if not relevant_substr or k <= 0:
        return float("nan")
    top = ranked_paths[:k]
    if not top:
        return 0.0
    hits = 0
    for path in top:
        pl = (path or "").lower()
        if any(s.lower() in pl for s in relevant_substr if s):
            hits += 1
    return hits / len(top)


def numeric_close(actual: str | float | None, expected: str | float | None, *, tol: float = 0.02) -> bool:
    if actual is None or expected is None:
        return False
    try:
        a = float(str(actual).replace(",", ""))
        e = float(str(expected).replace(",", ""))
    except (TypeError, ValueError):
        return str(actual).strip() == str(expected).strip()
    if math.isnan(a) or math.isnan(e):
        return False
    return abs(a - e) <= tol or (e != 0 and abs(a - e) / abs(e) <= 1e-6)


def confusion_pairs(
    pairs: list[tuple[str | None, str | None]],
) -> dict[str, dict[str, int]]:
    """Build expected→predicted counts (None → '∅')."""
    matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for expected, predicted in pairs:
        e = expected or "∅"
        p = predicted or "∅"
        matrix[e][p] += 1
    return {k: dict(v) for k, v in matrix.items()}


def summarize_case_scores(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    passed = sum(1 for r in results if r.get("passed") is True)
    failed = sum(1 for r in results if r.get("passed") is False)
    skipped = sum(1 for r in results if r.get("skipped"))
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": accuracy(passed, passed + failed),
    }


def _percentile(xs: list[float], pct: float) -> float:
    if not xs:
        return 0.0
    if len(xs) == 1:
        return xs[0]
    rank = min(len(xs) - 1, max(0, int(math.ceil(pct * len(xs)) - 1)))
    return xs[rank]


def latency_stats(values_ms: list[float]) -> dict[str, float | None]:
    if not values_ms:
        return {
            "avg": None,
            "median": None,
            "p50": None,
            "p95": None,
            "p99": None,
            "n": 0,
        }
    xs = sorted(values_ms)
    n = len(xs)
    avg = sum(xs) / n
    mid = xs[n // 2] if n % 2 == 1 else (xs[n // 2 - 1] + xs[n // 2]) / 2
    p50 = _percentile(xs, 0.50)
    p95 = _percentile(xs, 0.95)
    p99 = _percentile(xs, 0.99)
    return {
        "avg": round(avg, 2),
        "median": round(mid, 2),
        "p50": round(p50, 2),
        "p95": round(p95, 2),
        "p99": round(p99, 2),
        "n": n,
    }
