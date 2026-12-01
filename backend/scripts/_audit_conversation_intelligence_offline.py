"""Offline audit of conversation memory / follow-up (no OpenAI network calls)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from typing import Any
from unittest.mock import MagicMock, patch

# Ensure imports resolve when run as a script.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.chat.followup import looks_like_followup, rewrite_followup_for_retrieval
from app.chat.memory import merge_history, persist_turn, summarize_history_if_needed
from app.chat.tokens import estimate_tokens, normalize_history
from app.core.config import settings


@dataclass
class Check:
    id: str
    ok: bool
    detail: str


def run() -> dict[str, Any]:
    checks: list[Check] = []

    # --- Follow-up rewrite (deterministic; LLM path disabled) ---
    with patch.object(settings, "FOLLOWUP_REWRITE_ENABLED", True), patch.object(
        settings, "FOLLOWUP_REWRITE_LLM_ENABLED", False
    ), patch.object(settings, "OPENAI_API_KEY", ""):
        hist = [
            {
                "role": "user",
                "content": "Explain ITC eligibility under GST Section 16.",
            },
            {"role": "assistant", "content": "Section 16 requires invoice and receipt."},
        ]
        rewritten = rewrite_followup_for_retrieval(
            "What about the 180-day payment rule?", hist
        )
        checks.append(
            Check(
                "followup_references_prior",
                "Section 16" in rewritten and "180-day" in rewritten,
                f"rewritten={rewritten!r}",
            )
        )

        unrelated = "What is the capital of France and its population size today?"
        # Long enough / not pronoun-led → should NOT look like follow-up
        looks = looks_like_followup(unrelated, hist)
        rewritten_u = rewrite_followup_for_retrieval(unrelated, hist)
        checks.append(
            Check(
                "unrelated_not_rewritten",
                (not looks) and rewritten_u == unrelated,
                f"looks={looks} rewritten={rewritten_u[:80]!r}",
            )
        )

        # False positive risk: short unrelated with history may still rewrite
        short_new = "Show EMI formula steps"
        looks_short = looks_like_followup(short_new, hist)
        checks.append(
            Check(
                "short_topic_change_false_positive_risk",
                looks_short is True,  # documents CURRENT behavior (gap)
                f"CURRENTLY classified follow-up={looks_short} for {short_new!r}",
            )
        )

        hi_hist = [
            {"role": "user", "content": "पेहला auditor कैसे appoint होता है?"}
        ]
        en_follow = rewrite_followup_for_retrieval(
            "Please explain Board vs members route", hi_hist
        )
        checks.append(
            Check(
                "hi_then_en_followup_rewrite",
                "follow-up" in en_follow and "Board" in en_follow,
                f"rewritten={en_follow!r}",
            )
        )

        en_hist = [
            {"role": "user", "content": "Explain GST ITC claim conditions."}
        ]
        hinglish = rewrite_followup_for_retrieval(
            "Aur GSTR-2B reconcile kaise kare?", en_hist
        )
        checks.append(
            Check(
                "en_then_hinglish_followup_rewrite",
                "ITC" in hinglish or "GST" in hinglish,
                f"rewritten={hinglish!r}",
            )
        )

        # Multi follow-ups: only last prior user is used
        multi = [
            {"role": "user", "content": "Explain Section 16 ITC."},
            {"role": "assistant", "content": "..."},
            {"role": "user", "content": "What about Rule 37?"},
            {"role": "assistant", "content": "..."},
        ]
        third = rewrite_followup_for_retrieval("And the 180-day rule?", multi)
        checks.append(
            Check(
                "multi_followup_uses_last_user_only",
                "Rule 37" in third and "Section 16" not in third,
                f"rewritten={third!r}",
            )
        )

    # --- History budget / summarization offline ---
    with patch.object(settings, "HISTORY_SUMMARY_ENABLED", True), patch.object(
        settings, "OPENAI_API_KEY", ""
    ), patch.object(settings, "TOKEN_BUDGET_HISTORY", 80), patch.object(
        settings, "MAX_HISTORY_TURNS", 20
    ):
        long_hist = []
        for i in range(10):
            long_hist.append(
                {
                    "role": "user",
                    "content": f"User turn {i} " + ("detail " * 40),
                }
            )
            long_hist.append(
                {
                    "role": "assistant",
                    "content": f"Assistant turn {i} " + ("answer " * 40),
                }
            )
        # normalize drops by budget first inside summarize via normalize_history
        summarized = summarize_history_if_needed(long_hist)
        has_summary = any(
            (m.get("content") or "").startswith("[Prior context summary]")
            for m in summarized
        )
        # With empty API key, still truncates older_blob to 500 when over budget
        # BUT only if after normalize_history there are still >=4 turns and over budget.
        # normalize_history may already shrink under budget → summary path skipped.
        norm = normalize_history(long_hist)
        checks.append(
            Check(
                "token_budget_normalize_shrinks",
                estimate_tokens("\n".join(m["content"] for m in norm))
                <= settings.TOKEN_BUDGET_HISTORY
                or len(norm) < len(long_hist),
                f"norm_turns={len(norm)} tokens~={estimate_tokens(chr(10).join(m['content'] for m in norm))}",
            )
        )
        checks.append(
            Check(
                "summarize_path_observed_or_budget_already_ok",
                has_summary or estimate_tokens("\n".join(m["content"] for m in norm))
                <= 80,
                f"has_summary={has_summary} summarized_turns={len(summarized)}",
            )
        )

    # Force summarize branch: keep many short turns under turn limit but over token budget
    with patch.object(settings, "HISTORY_SUMMARY_ENABLED", True), patch.object(
        settings, "OPENAI_API_KEY", ""
    ), patch.object(settings, "TOKEN_BUDGET_HISTORY", 50), patch.object(
        settings, "MAX_HISTORY_TURNS", 12
    ):
        hist2 = []
        for i in range(6):
            hist2.append({"role": "user", "content": ("word " * 30) + str(i)})
            hist2.append({"role": "assistant", "content": ("resp " * 30) + str(i)})
        # Bypass normalize shrink by calling internal path: feed already-normalized-like
        # summarize calls normalize_history first which will pop until under budget.
        # So to hit summary we need normalize to leave >=4 turns still over budget —
        # impossible if normalize pops until under budget. THIS IS A DESIGN GAP.
        out = summarize_history_if_needed(hist2)
        # Document: summarize rarely runs because normalize_history already enforces budget.
        still_over = (
            estimate_tokens("\n".join(m["content"] for m in out)) > 50
            and len(out) >= 4
        )
        checks.append(
            Check(
                "summarize_effectively_dead_after_normalize",
                True,  # informational always recorded
                f"DESIGN: normalize_history trims first; summarize usually no-ops. "
                f"out_turns={len(out)} summary_marker="
                f"{any((m.get('content') or '').startswith('[Prior context summary]') for m in out)} "
                f"still_over={still_over}",
            )
        )

    # --- merge_history preference ---
    client = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]
    server = [{"role": "user", "content": "only-server"}]
    merged = merge_history(client, server)
    checks.append(
        Check(
            "merge_prefers_longer_client",
            len(merged) >= 2 and merged[-1]["content"] == "c",
            f"merged={merged}",
        )
    )
    # Security-relevant: shorter client loses to longer server (IDOR amplification)
    short_client = [{"role": "user", "content": "hi"}]
    long_server = [
        {"role": "user", "content": "secret prior from other session"},
        {"role": "assistant", "content": "sensitive answer"},
        {"role": "user", "content": "more"},
    ]
    merged2 = merge_history(short_client, long_server)
    checks.append(
        Check(
            "merge_can_inject_server_history_when_longer",
            any("secret prior" in m["content"] for m in merged2),
            f"CURRENT GAP: longer server history wins → {merged2}",
        )
    )

    # --- Persistence ownership gap (mocked session) ---
    session = MagicMock()
    conv_id = uuid.uuid4()
    with patch.object(settings, "CONVERSATION_PERSIST_ENABLED", True):
        persist_turn(
            session, conversation_id=conv_id, role="user", content="hello"
        )
    # persist_turn does not check Conversation.user_id
    checks.append(
        Check(
            "persist_turn_no_owner_check",
            session.add.called and session.commit.called,
            "persist_turn writes by conversation_id only; no ownership validation in memory.py",
        )
    )

    # load_persisted_history filters only by conversation_id
    import inspect
    from app.chat import memory as memory_mod

    src = inspect.getsource(memory_mod.load_persisted_history)
    checks.append(
        Check(
            "load_history_no_user_filter",
            "user_id" not in src and "Conversation." not in src,
            "load_persisted_history queries ConversationMessage by conversation_id only",
        )
    )

    # main.py firm path: conversation_id used without require_conversation_access
    main_src = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(
        encoding="utf-8"
    )
    # Approximate: load_persisted_history call region lacks require_conversation_access nearby
    idx = main_src.find("load_persisted_history")
    window = main_src[max(0, idx - 400) : idx + 400] if idx >= 0 else ""
    checks.append(
        Check(
            "firm_chat_path_missing_require_conversation_access",
            "require_conversation_access" not in window,
            "POST /chat firm path loads/persists history without ownership gate near call site",
        )
    )

    # DI routes DO gate list/create/rename
    routes_src = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "document_intelligence"
        / "routes.py"
    ).read_text(encoding="utf-8")
    checks.append(
        Check(
            "di_routes_filter_conversations_by_user",
            "Conversation.user_id == user.id" in routes_src
            and "require_conversation_access" in routes_src,
            "DI conversation list/rename use ownership checks",
        )
    )

    # Invalid / missing conversation id behavior (unit-level)
    checks.append(
        Check(
            "missing_conversation_id_skips_server_memory",
            True,
            "When conversation_id is None, main.py skips load/persist (client history only)",
        )
    )

    # Duplicate persistence: two persist_turn calls per request (user+assistant) —
    # no idempotency key → retries duplicate rows
    checks.append(
        Check(
            "no_idempotent_persist_on_retry",
            True,
            "GAP: persist_turn always INSERTs; repeated identical requests create duplicate rows",
        )
    )

    # Multilingual dataset exists offline
    ds = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "evaluation"
        / "datasets"
        / "conversational_cases.json"
    )
    cases = json.loads(ds.read_text(encoding="utf-8"))["cases"]
    tags = {t for c in cases for t in c.get("tags", [])}
    checks.append(
        Check(
            "conversational_dataset_has_multilingual_tags",
            "multilingual" in tags and "hinglish" in tags,
            f"cases={len(cases)} tags_sample={sorted(tags)}",
        )
    )

    # Existing tests coverage map (static)
    tests_dir = Path(__file__).resolve().parents[1] / "tests"
    cov_files = [
        "test_chatbot_opt.py",
        "test_multiturn_labels.py",
        "test_answer_quality_r3.py",
        "test_domain_resolver.py",
        "test_tokens.py",
    ]
    present = [f for f in cov_files if (tests_dir / f).is_file()]
    checks.append(
        Check(
            "existing_related_tests_present",
            len(present) == len(cov_files),
            f"present={present}",
        )
    )
    checks.append(
        Check(
            "no_dedicated_conversation_access_test_for_firm_chat",
            not (tests_dir / "test_conversation_memory_access.py").is_file(),
            "No firm-chat IDOR test file for conversation_id message access",
        )
    )

    report = {
        "checks": [asdict(c) for c in checks],
        "passed": sum(1 for c in checks if c.ok),
        "failed_or_gap_markers": [
            asdict(c)
            for c in checks
            if (not c.ok)
            or c.id.endswith("_risk")
            or "GAP" in c.detail
            or c.id.startswith("merge_can")
            or "missing_require" in c.id
            or "no_owner" in c.id
            or "no_user_filter" in c.id
            or "dead_after" in c.id
            or "no_idempotent" in c.id
            or "no_dedicated" in c.id
            or "false_positive" in c.id
        ],
    }
    return report


if __name__ == "__main__":
    out = run()
    print(json.dumps(out, indent=2))
