"""Backward-compatible re-export of chat answer generation.

Canonical implementation: ``app.chat.answer.answer_from_chunks``.
"""

from app.chat.answer import answer_from_chunks

__all__ = ["answer_from_chunks"]
