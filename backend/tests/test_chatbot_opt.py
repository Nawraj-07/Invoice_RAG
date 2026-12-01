"""Unit tests for chatbot optimization modules (no live LLM/Qdrant)."""

from __future__ import annotations

from app.chat.followup import looks_like_followup, rewrite_followup_for_retrieval
from app.chat.memory import merge_history, summarize_history_if_needed
from app.chat.tokens import UsageAccumulator
from app.core.config import settings
from app.evaluation.baseline import compare_baselines, run_baseline
from app.evaluation.metrics import latency_stats


def test_latency_stats_includes_p99():
    stats = latency_stats([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
    assert stats["n"] == 10
    assert stats["p50"] is not None
    assert stats["p95"] is not None
    assert stats["p99"] is not None
    assert stats["p99"] >= stats["p95"]


def test_usage_accumulator_tracks_router_and_embed():
    usage = UsageAccumulator()

    class _U:
        prompt_tokens = 10
        completion_tokens = 5
        total_tokens = 15

    class _R:
        usage = _U()

    usage.add_from_response(_R(), model="m", kind="router")
    usage.add_embedding(model="e", tokens=8, texts=1)
    d = usage.as_dict()
    assert d["llm_calls"] == 1
    assert d["router_calls"] == 1
    assert d["embed_calls"] == 1
    assert d["embed_tokens"] == 8
    assert "router" in d["call_kinds"]
    assert "embedding" in d["call_kinds"]


def test_followup_rewrite_deterministic(monkeypatch):
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_ENABLED", True)
    monkeypatch.setattr(settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False)
    hist = [{"role": "user", "content": "Explain ITC under section 16"}]
    out = rewrite_followup_for_retrieval("what about 180 days?", hist)
    assert "180" in out.lower() or "follow-up" in out.lower()
    assert looks_like_followup("what about it?", hist)


def test_merge_history_server_authoritative_allows_aligned_extension():
    client = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]
    server = [{"role": "user", "content": "a"}]
    merged = merge_history(client, server)
    # Single-turn server: aligned overlap may append client continuation.
    assert merged[0] == {"role": "user", "content": "a"}
    assert len(merged) >= 2


def test_summarize_history_noop_when_short(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_SUMMARY_ENABLED", True)
    hist = [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ]
    assert summarize_history_if_needed(hist) == hist


def test_baseline_offline_writes_artifacts(tmp_path):
    report = run_baseline(
        live_answers=False,
        live_retrieval=False,
        out_dir=tmp_path,
        r5_limit=3,
    )
    assert report["run_id"]
    assert (tmp_path / "BASELINE_LATEST.json").exists()
    assert (tmp_path / "BASELINE_LATEST.md").exists()
    assert len(report["answer_cases"]) == 3
    assert report["answer_summary"]["eligible"] == 3
    assert report["answer_summary"]["skipped"] == 3
    assert report["answer_summary"]["executed"] == 0
    assert report["latency"]["success_only"] is True


def test_compare_baselines_detects_hit_regression(tmp_path):
    before = {
        "run_id": "a",
        "latency": {"avg": 100, "p95": 200},
        "retrieval_summary": {"hit_at_3_avg": 1.0, "mrr_avg": 1.0},
    }
    after = {
        "run_id": "b",
        "latency": {"avg": 90, "p95": 180},
        "retrieval_summary": {"hit_at_3_avg": 0.8, "mrr_avg": 0.8},
    }
    p1 = tmp_path / "before.json"
    p2 = tmp_path / "after.json"
    import json

    p1.write_text(json.dumps(before), encoding="utf-8")
    p2.write_text(json.dumps(after), encoding="utf-8")
    delta = compare_baselines(p1, p2)
    assert delta["passed"] is False
    assert "hit_at_3_regression" in delta["regressions"]
