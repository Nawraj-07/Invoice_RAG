"""Deterministic multilingual PDF→Excel intent detection — never calls an LLM.

Supported input languages / scripts (phrase-pattern based, not universal NLU):
  - English (en)
  - Hindi Devanagari (hi)
  - Hinglish / Roman Hindi (hi-Latn)
  - Spanish (es)
  - French (fr)
  - Arabic (ar)

Design: language-specific phrase lists + cross-language structural signals
(document + convert-verb + spreadsheet target). No OpenAI / translation.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Language phrase registry — extend here without rewriting the router.
# ---------------------------------------------------------------------------

# Explicit full-phrase / clause patterns per language (applied after normalize).
_LANGUAGE_PHRASES: dict[str, tuple[str, ...]] = {
    "en": (
        r"convert\s+(this\s+)?(pdf|document|file|statement|report|return)?\s*(to|into)\s+(excel|xcel|xlsx|spreadsheet)",
        r"convert\s+to\s+(excel|xcel|xlsx|spreadsheet)",
        r"pdf\s+to\s+(excel|xcel|xlsx)",
        r"(file|document|statement|pdf)\s+to\s+(excel|xcel|xlsx|spreadsheet)",
        r"export\s+(this\s+)?(pdf|tables?|statement|file)\s+to\s+(excel|xcel|xlsx)",
        r"extract\s+(all\s+)?tables?\s+(from\s+)?(this\s+)?(pdf|document|file)?",
        r"make\s+(an?\s+)?(excel|xcel)\s+(from|of)\s+(this\s+)?pdf",
        r"create\s+(an?\s+)?(excel|xcel)\s+(workbook|file|sheet)",
        r"change\s+(this\s+)?(pdf|file|document)\s+(to|into)\s+(excel|xcel|xlsx)",
        r"turn\s+(this\s+)?(pdf|file)\s+into\s+(excel|xcel|xlsx|a\s+spreadsheet)",
        r"to\s+xlsx\b",
    ),
    "hi-Latn": (
        # Iss file / is PDF ko excel mein convert kro/karo
        r"(iss?|is|ye|yeh|isko|usko)?\s*(file|pdf|document|statement).{0,40}"
        r"(excel|xcel|xlsx).{0,30}(convert|konvert|badal|bana|nikal).{0,20}"
        r"(karo|kro|kardo|kar\s*do|do|dijie|diijiye)?",
        r"(iss?|is|ye|yeh)?\s*(file|pdf).{0,20}(ko|ko)?\s*(excel|xcel|xlsx)\s*"
        r"(mein|me|m|main)\s*(convert|konvert|badal).{0,15}(karo|kro|do)?",
        r"(pdf|file|statement).{0,20}se\s+(excel|xcel|xlsx)\s+(bana|banao|bana\s*do)",
        r"(excel|xcel|xlsx)\s+(banao|bana|bana\s*do|chahiye)",
        r"(excel|xcel|xlsx)\s+(mein|me|m|main)\s+(chahiye|convert|badal)",
        r"(isko|usko|ise)\s+(excel|xcel|xlsx).{0,20}(sheet|mein|me)?.{0,15}"
        r"(nikal|bana|convert|badal).{0,10}(do|karo|kro)?",
        r"bank\s+statement.{0,30}(excel|xcel|xlsx).{0,20}(convert|badal|bana)",
        r"(iss?|is)\s*(file|pdf).{0,20}(xlsx|excel|xcel)\s+bana",
        # Compact chat: "iss file to excel m convert kro"
        r"(file|pdf|document|statement)\s+to\s+(excel|xcel|xlsx).{0,20}convert",
        r"(excel|xcel|xlsx).{0,20}convert\s+(karo|kro|kardo|do)",
    ),
    "hi": (
        # Devanagari — keep flexible spacing around Latin "Excel"/"PDF"
        r"(इस|ये|वह)?\s*(pdf|पीडीएफ|फाइल|फ़ाइल|दस्तावेज़|दस्तावेज).{0,40}"
        r"(excel|एक्सेल|xlsx).{0,30}(बदल|कन्वर्ट|कनवर्ट|बना|निकाल|चाहिए)",
        r"(pdf|पीडीएफ|फाइल|फ़ाइल).{0,20}(को)?\s*(excel|एक्सेल).{0,15}"
        r"(में|मे)\s*(बदल|कन्वर्ट|कनवर्ट|बना|निकाल)",
        r"(pdf|पीडीएफ).{0,20}(से)\s*(excel|एक्सेल)\s*(बना|बना\s*दो|बनाओ)",
        r"(मुझे|हमें)?.{0,15}(pdf|पीडीएफ).{0,20}(की|की)?\s*(excel|एक्सेल)\s*(फाइल|फ़ाइल)?\s*चाहिए",
        r"(इस|ये)\s*(दस्तावेज़|दस्तावेज|फाइल|फ़ाइल).{0,20}(excel|एक्सेल).{0,15}(में|मे)\s*(निकाल|बदल)",
    ),
    "es": (
        r"convertir\s+(este\s+|el\s+)?(pdf|archivo|documento)\s+(a|en)\s+(excel|xlsx)",
        r"haz\s+(este\s+)?pdf\s+a\s+excel",
        r"pasa(r)?\s+(este\s+|el\s+)?(pdf|archivo)\s+a\s+(excel|xlsx)",
        r"exportar\s+(este\s+|el\s+)?(pdf|archivo)\s+a\s+(excel|xlsx)",
        r"(pdf|archivo)\s+a\s+(excel|xlsx)",
    ),
    "fr": (
        r"convertir\s+(ce\s+|le\s+)?(pdf|fichier|document)\s+en\s+(excel|xlsx)",
        r"transformer\s+(ce\s+|le\s+)?(pdf|fichier)\s+en\s+(excel|xlsx)",
        r"exporter\s+(ce\s+|le\s+)?(pdf|fichier)\s+en\s+(excel|xlsx)",
        r"(pdf|fichier)\s+en\s+(excel|xlsx)",
        r"faire\s+(un\s+)?(excel|xlsx)\s+(depuis|à\s+partir\s+de)\s+(ce\s+)?pdf",
    ),
    "ar": (
        r"حو[ّ]?ل\s+(ملف\s+)?pdf\s+(إلى|الى)\s*(excel|إكسل|اكسل|xlsx)",
        r"تحويل\s+(ملف\s+)?pdf\s+(إلى|الى)\s*(excel|إكسل|اكسل|xlsx)",
        r"اجعل\s+(هذا\s+)?(pdf|الملف)\s+(excel|إكسل|اكسل)",
        r"pdf\s+(إلى|الى)\s*(excel|إكسل|اكسل|xlsx)",
    ),
}

# Cross-language structural tokens (normalized lowercase / script preserved where needed).
_DOC_TOKENS = (
    "pdf",
    "file",
    "document",
    "statement",
    "archivo",
    "fichier",
    "documento",
    "ملف",
    "फाइल",
    "फ़ाइल",
    "दस्तावेज",
    "दस्तावेज़",
    "पीडीएफ",
    "bank statement",
)

_SHEET_TOKENS = (
    "excel",
    "xcel",
    "xlsx",
    "spreadsheet",
    "excel sheet",
    "spreadsheet",
    "hoja de calculo",
    "feuille excel",
    "feuille de calcul",
    "إكسل",
    "اكسل",
    "एक्सेल",
)

_CONVERT_TOKENS = (
    "convert",
    "konvert",
    "export",
    "extract",
    "make",
    "create",
    "change",
    "turn into",
    "badal",
    "bana",
    "banao",
    "nikal",
    "chahiye",
    "convertir",
    "transformer",
    "exporter",
    "pasar",
    "haz",
    "حول",
    "حوّل",
    "تحويل",
    "بदल",
    "कन्वर्ट",
    "कनवर्ट",
    "बना",
    "निकाल",
    "चाहिए",
)

# Ordinary document Q&A — must NOT become conversion even if PDF/Excel words appear.
_NON_CONVERSION_RE = re.compile(
    r"(?is)("
    r"\b(summarise|summarize|analyse|analyze|compare|explain|describe)\b|"
    r"\bwhat\s+is\s+(written\s+)?in\b|"
    r"\btell\s+me\s+about\b|"
    r"\bask\s+about\b|"
    r"\bquestions?\s+about\b|"
    r"\bwhat\s+is\s+excel\s+used\s+for\b|"
    r"\bkya\s+likha\b|"
    r"क्या\s*लिखा|"
    r"\bclosing\s+balance\b(?!.*\b(convert|excel|xlsx)\b)"
    r")"
)

_SUPPORTED_LANGUAGES = tuple(_LANGUAGE_PHRASES.keys())


@dataclass(frozen=True)
class ConversionIntentMatch:
    matched: bool
    language: str | None = None
    reason: str | None = None
    pattern: str | None = None


def supported_intent_languages() -> tuple[str, ...]:
    """Languages with registered conversion phrase patterns."""
    return _SUPPORTED_LANGUAGES


def normalize_intent_text(text: str) -> str:
    """NFKC + casefold + whitespace collapse. Preserves non-Latin scripts."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = t.casefold()
    # Normalize common Hinglish particles / typos lightly
    t = t.replace("xls x", "xlsx")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _contains_any(text: str, tokens: tuple[str, ...]) -> bool:
    return any(tok in text for tok in tokens)


def _structural_conversion_signal(text: str) -> bool:
    """doc + spreadsheet + convert-verb co-occurrence (order-flexible)."""
    has_doc = _contains_any(text, _DOC_TOKENS)
    has_sheet = _contains_any(text, _SHEET_TOKENS)
    has_verb = _contains_any(text, _CONVERT_TOKENS)
    if has_doc and has_sheet and has_verb:
        return True
    # "pdf to excel" / "archivo a excel" without explicit verb
    if has_doc and has_sheet and re.search(
        r"(?is)\b(to|into|a|en|إلى|الى|में|मे|m|mein|main)\b", text
    ):
        # Require a short window between doc and sheet tokens
        for d in _DOC_TOKENS:
            for s in _SHEET_TOKENS:
                if d in text and s in text:
                    i, j = text.find(d), text.find(s)
                    if abs(i - j) <= 48:
                        return True
    return False


def detect_conversion_intent_detail(question: str) -> ConversionIntentMatch:
    """Return structured match info for logging / tests."""
    raw = (question or "").strip()
    if not raw or len(raw) > 2000:
        return ConversionIntentMatch(False, reason="empty_or_too_long")

    text = normalize_intent_text(raw)

    # Explicit Q&A blockers — only when no conversion phrase also matches.
    qa_blocked = bool(_NON_CONVERSION_RE.search(text))

    for lang, phrases in _LANGUAGE_PHRASES.items():
        for pat in phrases:
            if re.search(pat, text, flags=re.IGNORECASE | re.DOTALL):
                if qa_blocked and lang == "en" and not _structural_conversion_signal(text):
                    # "Explain Excel in this PDF" style — keep as chat
                    continue
                return ConversionIntentMatch(
                    True, language=lang, reason="phrase", pattern=pat
                )

    if _structural_conversion_signal(text):
        if qa_blocked and not re.search(
            r"(?is)\b(convert|export|extract|badal|bana|حو|تحويل|convertir)\b", text
        ):
            return ConversionIntentMatch(False, reason="qa_block")
        return ConversionIntentMatch(
            True, language="structural", reason="doc_sheet_verb"
        )

    if qa_blocked:
        return ConversionIntentMatch(False, reason="qa_block")
    return ConversionIntentMatch(False, reason="no_match")


def detect_conversion_intent(question: str) -> bool:
    """Return True only for clear PDF→Excel / extract-tables requests."""
    return detect_conversion_intent_detail(question).matched
