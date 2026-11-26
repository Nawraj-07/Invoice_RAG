"""Token budget helper tests."""

from __future__ import annotations

from app.chat.tokens import (
    budget_hit_texts,
    estimate_tokens,
    filter_hits_by_score,
    normalize_history,
    trim_to_token_budget,
)


def test_estimate_and_trim():
    assert estimate_tokens("abcd") == 1
    trimmed = trim_to_token_budget("x" * 400, budget=10)
    assert "truncated" in trimmed
    assert estimate_tokens(trimmed) <= 15


def test_filter_hits_by_score():
    hits = [
        {"score": 0.9, "text": "a"},
        {"score": 0.2, "text": "b"},
    ]
    kept = filter_hits_by_score(hits, min_score=0.45)
    assert len(kept) == 1
    assert kept[0]["text"] == "a"


def test_budget_hit_texts_dedupes():
    hits = [
        {"score": 0.9, "text": "same chunk text " * 20},
        {"score": 0.8, "text": "same chunk text " * 20},
        {"score": 0.7, "text": "different material here"},
    ]
    out = budget_hit_texts(hits, budget=500)
    assert len(out) == 2


def test_normalize_history_limits_turns():
    history = [
        {"role": "user", "content": f"q{i}"} for i in range(20)
    ]
    out = normalize_history(history, max_turns=4, budget=5000)
    assert len(out) == 4
