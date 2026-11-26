"""Chat retrieval answer helpers (public import path).

Exports are lazy to avoid circular imports with domain_intelligence.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "answer_from_chunks",
    "answer_question",
    "classify_query",
    "try_calculate",
]


def __getattr__(name: str) -> Any:
    if name == "answer_from_chunks":
        from app.chat.answer import answer_from_chunks

        return answer_from_chunks
    if name == "answer_question":
        from app.chat.orchestrate import answer_question

        return answer_question
    if name == "classify_query":
        from app.chat.router import classify_query

        return classify_query
    if name == "try_calculate":
        from app.chat.calc import try_calculate

        return try_calculate
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
