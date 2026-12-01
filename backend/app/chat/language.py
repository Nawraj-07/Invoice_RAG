"""Query language detection and EN translation for retrieval."""

from __future__ import annotations

import re

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

from app.chat.tokens import UsageAccumulator
from app.core.config import settings
from app.core.openai_client import get_openai_client

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_RE = re.compile(
    r"\b("
    r"kya|hai|hain|ke|ki|ka|mein|me|pe|par|batao|bataye|samjhao|"
    r"hamare|hamara|kitna|kab|kaise|nahi|nahin|please\s+batao|"
    r"hisab|hisaab|document[s]?\s+ke"
    r")\b",
    re.I,
)


def detect_language(text: str) -> str:
    """Return ``en``, ``hi``, or ``hinglish``."""
    cleaned = (text or "").strip()
    if not cleaned:
        return "en"
    if _DEVANAGARI_RE.search(cleaned):
        # Mixed Devanagari + Latin technical terms still count as Hindi register.
        return "hi"
    if _HINGLISH_RE.search(cleaned):
        return "hinglish"
    return "en"


def needs_english_retrieval_query(text: str) -> bool:
    lang = detect_language(text)
    return lang in {"hi", "hinglish"}


def translate_query_to_english(
    text: str,
    *,
    usage: UsageAccumulator | None = None,
) -> str:
    """Short translation for embedding/FTS only. Returns original on failure."""
    cleaned = (text or "").strip()
    if not cleaned:
        return cleaned
    if detect_language(cleaned) == "en":
        return cleaned
    if not settings.OPENAI_API_KEY:
        return cleaned

    try:
        client = get_openai_client(timeout=60.0)
        response = client.chat.completions.create(
            model=settings.CHAT_MODEL_SIMPLE,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Translate the user question into clear English for "
                        "document search. Keep legal terms (GST, CGST, TDS, "
                        "Section numbers, Act names). Output ONLY the English "
                        "query, no quotes or commentary."
                    ),
                },
                {"role": "user", "content": cleaned},
            ],
            temperature=0,
            max_tokens=200,
        )
    except (
        AuthenticationError,
        RateLimitError,
        APIConnectionError,
        APITimeoutError,
        APIError,
    ):
        return cleaned

    translated = (response.choices[0].message.content or "").strip()
    if usage is not None:
        usage.add_from_response(
            response, model=settings.CHAT_MODEL_SIMPLE, kind="translate"
        )
    return translated or cleaned
