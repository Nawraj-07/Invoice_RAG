"""Approximate token budgeting and usage helpers (no tiktoken dependency)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.config import settings


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def trim_to_token_budget(text: str, budget: int) -> str:
    if estimate_tokens(text) <= budget:
        return text
    # Keep head; mark truncation.
    max_chars = max(32, budget * 4)
    return text[: max_chars - 20].rstrip() + "\n…[truncated]"


def filter_hits_by_score(
    hits: list[dict],
    *,
    min_score: float | None = None,
) -> list[dict]:
    threshold = (
        settings.RETRIEVAL_SCORE_MIN if min_score is None else min_score
    )
    kept = [h for h in hits if float(h.get("score") or 0) >= threshold]
    return kept


def budget_hit_texts(hits: list[dict], *, budget: int | None = None) -> list[dict]:
    """Copy hits with text trimmed to fit a shared token budget.

    Round 3: dedupe near-identical text and cap chunks per document so one
    PDF cannot dominate the entire context window.
    """
    limit = settings.TOKEN_BUDGET_CONTEXT if budget is None else budget
    remaining = limit
    out: list[dict] = []
    seen_text: set[str] = set()
    per_doc: dict[int, int] = {}
    max_per_doc = 3
    for hit in hits:
        text = (hit.get("text") or "").strip()
        if not text:
            continue
        key = re.sub(r"\s+", " ", text[:200].lower())
        if key in seen_text:
            continue
        doc_id = hit.get("document_id")
        if doc_id is not None:
            did = int(doc_id)
            if per_doc.get(did, 0) >= max_per_doc:
                continue
        seen_text.add(key)
        cost = estimate_tokens(text)
        if cost > remaining and out:
            break
        if cost > remaining:
            text = trim_to_token_budget(text, remaining)
            cost = estimate_tokens(text)
        remaining -= cost
        trimmed = dict(hit)
        trimmed["text"] = text
        out.append(trimmed)
        if doc_id is not None:
            per_doc[int(doc_id)] = per_doc.get(int(doc_id), 0) + 1
        if remaining <= 0:
            break
    return out


def budget_web_results(
    results: list[dict], *, budget: int | None = None
) -> list[dict]:
    limit = settings.TOKEN_BUDGET_WEB if budget is None else budget
    remaining = limit
    out: list[dict] = []
    for item in results:
        snippet = (item.get("snippet") or "")[:400]
        title = item.get("title") or ""
        block = f"{title}\n{snippet}"
        cost = estimate_tokens(block)
        if cost > remaining and out:
            break
        remaining -= cost
        copy = dict(item)
        copy["snippet"] = snippet
        out.append(copy)
        if remaining <= 0:
            break
    return out


def clean_history_messages(history: list[dict] | None) -> list[dict]:
    """Keep valid user/assistant turns only (no turn/token budget trim)."""
    if not history:
        return []
    cleaned: list[dict] = []
    for item in history:
        role = (item.get("role") or "").strip().lower()
        content = (item.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        cleaned.append({"role": role, "content": content})
    return cleaned


def normalize_history(
    history: list[dict] | None,
    *,
    max_turns: int | None = None,
    budget: int | None = None,
) -> list[dict]:
    """Keep recent user/assistant turns within turn and token budgets."""
    cleaned = clean_history_messages(history)
    if not cleaned:
        return []
    turns = settings.MAX_HISTORY_TURNS if max_turns is None else max_turns
    tok_budget = settings.TOKEN_BUDGET_HISTORY if budget is None else budget
    cleaned = cleaned[-turns:]
    # Trim from the oldest until under budget.
    while cleaned and estimate_tokens(
        "\n".join(m["content"] for m in cleaned)
    ) > tok_budget:
        cleaned.pop(0)
    return cleaned


@dataclass
class UsageAccumulator:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    calls: int = 0
    embed_calls: int = 0
    embed_tokens: int = 0
    router_calls: int = 0
    models: list[str] = field(default_factory=list)
    call_kinds: list[str] = field(default_factory=list)

    def add_from_response(
        self,
        response,
        *,
        model: str,
        kind: str = "chat",
    ) -> None:
        usage = getattr(response, "usage", None)
        pt = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
        ct = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
        tt = int(getattr(usage, "total_tokens", 0) or (pt + ct)) if usage else 0
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.total_tokens += tt
        self.calls += 1
        self.models.append(model)
        self.call_kinds.append(kind)
        if kind == "router":
            self.router_calls += 1

    def add_embedding(
        self,
        *,
        model: str,
        tokens: int | None = None,
        texts: int = 1,
    ) -> None:
        self.embed_calls += max(1, texts)
        if tokens:
            self.embed_tokens += int(tokens)
            self.total_tokens += int(tokens)
        self.models.append(model)
        self.call_kinds.append("embedding")

    def as_dict(self) -> dict:
        est = None
        billable = self.prompt_tokens + self.completion_tokens
        if billable or self.embed_tokens:
            embed_price = getattr(
                settings, "PRICE_EMBED_PER_1M", settings.PRICE_INPUT_PER_1M
            )
            est = round(
                (self.prompt_tokens / 1_000_000) * settings.PRICE_INPUT_PER_1M
                + (self.completion_tokens / 1_000_000)
                * settings.PRICE_OUTPUT_PER_1M
                + (self.embed_tokens / 1_000_000) * embed_price,
                6,
            )
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "llm_calls": self.calls,
            "embed_calls": self.embed_calls,
            "embed_tokens": self.embed_tokens,
            "router_calls": self.router_calls,
            "models": list(dict.fromkeys(self.models)),
            "call_kinds": list(self.call_kinds),
            "estimated_cost_usd": est,
        }
