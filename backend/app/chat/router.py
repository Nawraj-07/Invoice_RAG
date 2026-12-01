"""Classify chat questions into assistant routes (heuristics + optional LLM)."""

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

ROUTE_CONVERSATIONAL = "conversational"
ROUTE_FIRM = "firm_documents"
ROUTE_GENERAL = "general_knowledge"
ROUTE_PROFESSIONAL = "professional"
ROUTE_WEB = "web_search"
ROUTE_HYBRID = "hybrid"
ROUTE_CALCULATION = "calculation"
ROUTE_WRITING = "writing"
ROUTE_INSUFFICIENT = "insufficient_evidence"

_VALID_ROUTES = {
    ROUTE_CONVERSATIONAL,
    ROUTE_FIRM,
    ROUTE_GENERAL,
    ROUTE_PROFESSIONAL,
    ROUTE_WEB,
    ROUTE_HYBRID,
    ROUTE_CALCULATION,
    ROUTE_WRITING,
}

_CONVERSATIONAL_RE = re.compile(
    r"^\s*("
    r"hi+|hello+|hey+|thanks|thank\s*you|ok+|okay|bye+|good\s*(morning|evening|afternoon)|"
    r"how\s+are\s+you|what\s+can\s+you\s+do|who\s+are\s+you|"
    r"help\s*me\??|can\s+you\s+help|"
    r"make\s+it\s+shorter|explain\s+(again|simply)|"
    r"i\s+don'?t\s+understand|simple\s+(words|language)|"
    r"bhai\s+simple|yaar\s+"
    r")\b",
    re.I,
)

_CALC_RE = re.compile(
    r"\b("
    r"calculate|computation|compute|emi|compound\s+interest|simple\s+interest|"
    r"\d+\s*%\s*of|gst\s+\d+|tds\s+(at|@|on)|"
    # Arithmetic: do NOT treat Rule/Section "36/37" as division.
    r"\d+\s*[\+\-\*×÷]\s*\d+|\d+\s+/\s+\d+|"
    r"(?:rs\.?|₹)?\s*\d[\d,]*\s*(?:par|pe|per|on)\s+\d+\s*%\s*gst|"
    r"\d+\s*%\s*gst\s*(?:kitna|how\s+much)|"
    r"gst\s*(?:kitna|how\s+much)"
    r")\b",
    re.I,
)

_FOLLOWUP_GENERAL_RE = re.compile(
    r"\b("
    r"market\s+average|industry\s+average|generally|in\s+general|"
    r"what\s+about\s+the\s+market|typical\s+market|outside\s+(the\s+)?firm|"
    r"general\s+(fee|practice|knowledge)|market\s+rate"
    r")\b",
    re.I,
)

# Explicit general advice — must NOT refuse solely for lack of firm PDFs.
_GENERAL_RECOMMENDATION_RE = re.compile(
    r"\b("
    r"general\s+(business\s+)?recommendations?|"
    r"practical\s+recommendations?|"
    r"best\s+practices?|"
    r"suggest(ions?)?\b|"
    r"what\s+should\s+(we|i|a\s+firm)\s+do|"
    r"advice\s+for|"
    r"tips\s+for|"
    r"how\s+can\s+(we|i)\s+improve"
    r")\b",
    re.I,
)

_FIRM_RE = re.compile(
    r"\b("
    r"our client|our firm|our invoice|our documents?|indexed|"
    r"vendor on (this|the)|hans\s*sumitron|hans\s*i\s*tech|hans\s+invoice|"
    r"firm[- ]specific|client['’]?s?\s+(turnover|gst|invoice|account)|"
    r"from (the )?firm|internal (policy|audit|record)|"
    r"uploaded (tax |pdf )?documents?|audit report mein|"
    r"is invoice mein|yeh? document|uploaded agreement|"
    r"invoice\s*(mein|me|pe|par|ka|ki|ke)|invois|"
    r"in our files|from our files|in the corpus|"
    r"hamare\s+documents?|hamara\s+document|"
    r"documents?\s+ke\s+hisaa?b|"
    r"according\s+to\s+(the\s+)?(firm\s+)?documents?|"
    r"prefer\s+firm\s+documents?|cite\s+firm|firm\s+guidance|"
    r"cite\s+pages?(?:\s+only\s+when\s+relevant)?|"
    r"page\s+number\s+ke\s+saath|"
    # Named corpus documents / codes should stay on firm retrieval.
    r"\d{2,4}md|master\s+directions?|accessibility\s+statement|"
    r"media\s+interactions?|cbs\s+commands?|"
    r"deposit\s+insurance|credit\s+information\s+companies|"
    r"engagement\s+letter|guidance\s+note|sample_bot|sample_dl|"
    r"draft\s+mrl|\bmrl\b|viewupload|beyond the balance|"
    r"local area banks|email for details from branch|"
    r"from (the )?(indexed|uploaded)\s+\w+\s+pdf|titled\s+.+\.pdf|"
    r"from our firm pdfs?|in the corpus|indexed firm"
    r")\b",
    re.I,
)

# Phrases that require retrieval before any general answer.
_FIRM_MANDATORY_RE = re.compile(
    r"\b("
    r"our documents?|hamare\s+documents?|hamara\s+document|"
    r"according\s+to\s+(the\s+)?(firm\s+)?documents?|"
    r"prefer\s+firm\s+documents?|cite\s+firm\s+guidance|"
    r"documents?\s+ke\s+hisaa?b|"
    r"from (the )?indexed firm|from our firm (pdfs?|files|documents?)"
    r")\b",
    re.I,
)

# Explicit file references / Master Direction codes → firm corpus, not web.
_NAMED_CORPUS_RE = re.compile(
    r"("
    r"\b\d{2,4}\s*md\b|"
    r"[\w\-()]+\.pdf\b|"
    r"hans\s*sumitron|hans\s*i\s*tech|hans\s+invoice|"
    r"viewupload|draft\s+(audit\s+)?engagement|draft\s+mrl|"
    r"media\s+interactions|guidance\s+note_?audit|"
    r"beyond the balance|cbs\s+commands"
    r")",
    re.I,
)

_LIVE_WEB_INTENT_RE = re.compile(
    r"\b("
    r"latest|current|recent|today|this week|this month|"
    r"as of now|right now|search (the )?(web|internet|online)|"
    r"look up online|from the internet|browse"
    r")\b",
    re.I,
)

_WEB_RE = re.compile(
    r"\b("
    r"latest|current|recent|today|this week|this month|"
    r"amendment|notification|circular|press release|gazette|"
    r"breaking|news|as of now|right now|"
    r"search (the )?(web|internet|online|google)|"
    r"look up online|from the internet|browse"
    r")\b",
    re.I,
)

_PROFESSIONAL_RE = re.compile(
    r"\b("
    r"gst|tds|tcs|income\s*tax|companies?\s+act|ind\s*as|ifrs|"
    r"section\s+\d+|mca|roc|rbi|sebi|icai|tax\s+audit|"
    r"44ab|44ad|44ada|presumptive|"
    r"statutory\s+audit|first\s+(statutory\s+)?auditor|"
    r"audit\s+evidence|assertions?|"
    r"bank(ing)?\s+audit|bank\s+reconcil|nostro|suspense\s+account|"
    r"balance\s+sheet|profit\s+and\s+loss|"
    r"depreciation|transfer\s+pricing|due\s+diligence|"
    r"financial\s+ratio|working\s+capital|annual\s+return|"
    r"input\s+(tax\s+)?credit|gstr|itr\b|assessment\s+year|"
    r"secretarial|labour\s+law|compliance|"
    r"expense\s+(discrep|misclass|recognition)|itc\b"
    r")\b",
    re.I,
)

_WRITING_RE = re.compile(
    r"\b("
    r"draft|write\s+(an?\s+)?email|write\s+(a\s+)?letter|"
    r"prepare\s+(a\s+)?note|wording\s+for|help\s+me\s+write"
    r")\b",
    re.I,
)

_GENERAL_RE = re.compile(
    r"^\s*("
    r"who (is|was|are)|what (is|are|was|were)|"
    r"explain|define|difference between|how does|"
    r"tell me about|meaning of|joke|movie|cricket|"
    r"motivational|suggest"
    r")\b",
    re.I,
)

_HINGLISH_RE = re.compile(
    r"\b(kon\s+h|kaun\s+h|kya\s+hai|kya\s+h|samjha\s+do|bana\s+de|"
    r"kaise\s+milega|kab\s+file|nahi\s+karta)\b",
    re.I,
)


def is_firm_mandatory_phrase(question: str) -> bool:
    """True when the user explicitly asks from firm / 'our' documents."""
    return bool(_FIRM_MANDATORY_RE.search(question or ""))


def is_general_followup(question: str) -> bool:
    """True when the user asks for market/general info (often after a firm ask)."""
    return bool(_FOLLOWUP_GENERAL_RE.search(question or ""))


def is_general_recommendation(question: str) -> bool:
    """True when the user explicitly wants general advice, not firm PDFs."""
    return bool(_GENERAL_RECOMMENDATION_RE.search(question or ""))


def is_itc_topic(question: str) -> bool:
    """True for GST Input Tax Credit / s.16 / GSTR-2B style questions."""
    return bool(
        re.search(
            r"\b(itc|input\s+tax\s+credit|section\s*16|gstr[\s-]*2b|"
            r"blocked\s+credit|rule\s*37|180[\s-]?day)\b",
            question or "",
            re.I,
        )
    )


def is_banking_audit_topic(question: str) -> bool:
    """True for banking / BRS / suspense / nostro audit questions."""
    return bool(
        re.search(
            r"\b(bank(ing)?\s+audit|bank\s+reconcil|brs|nostro|vostro|"
            r"inter[\s-]?branch|inter[\s-]?office|suspense|"
            r"stale\s+entr|long[\s-]?outstanding)\b",
            question or "",
            re.I,
        )
    )


def rewrite_embed_query_for_topic(question: str, base_embed: str | None = None) -> str:
    """Expand embed text for ITC / banking so dense+FTS find the right PDFs."""
    base = (base_embed or question or "").strip()
    extras: list[str] = []
    if is_itc_topic(question):
        extras.append(
            "CGST Act Section 16 Input Tax Credit conditions Rule 36 Rule 37 "
            "180 days payment Section 17(5) blocked credit GSTR-2B supplier "
            "reporting tax invoice debit note"
        )
    if is_banking_audit_topic(question):
        extras.append(
            "Guidance Note Audit of Banks bank reconciliation statement "
            "suspense account inter-branch inter-office nostro outstanding "
            "entries stale entries ageing subsequent clearance"
        )
    if not extras:
        return base
    return f"{base} {' '.join(extras)}"


def classify_query(
    question: str,
    *,
    use_llm: bool = True,
    history: list[dict] | None = None,
    usage: UsageAccumulator | None = None,
) -> str:
    """Return a routing label for ``question``."""
    cleaned = (question or "").strip()
    if not cleaned:
        raise ValueError("Question must not be empty.")

    # Follow-up market/general after a firm conversation must not stay on firm.
    if history and is_general_followup(cleaned):
        return ROUTE_GENERAL

    # Explicit "our/hamare / prefer firm documents" always forces firm retrieval first.
    if is_firm_mandatory_phrase(cleaned):
        return ROUTE_FIRM

    # Explicit general recommendations → professional GK (not firm refusal).
    if is_general_recommendation(cleaned):
        return ROUTE_PROFESSIONAL

    # Statutory tax-audit / first-auditor themes → professional unless firm-forced.
    if not _NAMED_CORPUS_RE.search(cleaned) and (
        re.search(r"\b(44ab|44ad|44ada|tax\s+audit|presumptive)\b", cleaned, re.I)
        or re.search(
            r"\b(first\s+(statutory\s+)?auditor|section\s*139\s*\(?\s*6)",
            cleaned,
            re.I,
        )
    ):
        return ROUTE_PROFESSIONAL

    heuristic = _heuristic_route(cleaned)
    if not use_llm or not settings.OPENAI_API_KEY:
        return heuristic

    if heuristic in {
        ROUTE_CONVERSATIONAL,
        ROUTE_CALCULATION,
        ROUTE_FIRM,
        ROUTE_WEB,
        ROUTE_HYBRID,
        ROUTE_WRITING,
    }:
        return heuristic
    if heuristic in {ROUTE_GENERAL, ROUTE_PROFESSIONAL} and (
        _GENERAL_RE.search(cleaned)
        or _HINGLISH_RE.search(cleaned)
        or _PROFESSIONAL_RE.search(cleaned)
    ):
        return heuristic

    llm_route = _llm_route(cleaned, usage=usage)
    return llm_route if llm_route in _VALID_ROUTES else heuristic


def _heuristic_route(question: str) -> str:
    firm = bool(_FIRM_RE.search(question))
    web = bool(_WEB_RE.search(question))
    calc = bool(_CALC_RE.search(question))
    professional = bool(_PROFESSIONAL_RE.search(question))
    writing = bool(_WRITING_RE.search(question))
    generalish = bool(
        _GENERAL_RE.search(question) or _HINGLISH_RE.search(question)
    )

    # Short greetings / thanks only — not drafting or calc asks.
    if (
        len(question) < 40
        and _CONVERSATIONAL_RE.search(question)
        and not writing
        and not calc
        and not firm
        and not web
        and not professional
    ):
        return ROUTE_CONVERSATIONAL

    named = bool(_NAMED_CORPUS_RE.search(question))
    live_web = bool(_LIVE_WEB_INTENT_RE.search(question))

    # Named PDFs / MD codes are firm retrieval unless the user clearly wants
    # live web updates (latest/today/search online).
    if (firm or named) and web and live_web:
        return ROUTE_HYBRID
    if firm or named:
        return ROUTE_FIRM
    if calc and not firm:
        return ROUTE_CALCULATION
    if web and professional:
        return ROUTE_WEB
    if web:
        return ROUTE_WEB
    # "Draft … engagement letter" is a document ask, not a writing task.
    if writing and not firm and not named:
        return ROUTE_WRITING
    if professional and not firm and not named:
        # Timeless professional explanation unless "latest/current" (web).
        return ROUTE_PROFESSIONAL
    if generalish:
        return ROUTE_GENERAL
    return ROUTE_GENERAL


def _llm_route(
    question: str,
    *,
    usage: UsageAccumulator | None = None,
) -> str | None:
    try:
        client = get_openai_client(timeout=30.0)
        response = client.chat.completions.create(
            model=settings.CHAT_MODEL_SIMPLE,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Classify into exactly one label:\n"
                        "conversational, firm_documents, general_knowledge, "
                        "professional, web_search, hybrid, calculation, writing\n"
                        "Reply with only the label."
                    ),
                },
                {"role": "user", "content": question},
            ],
            temperature=0,
            max_tokens=20,
        )
    except (
        AuthenticationError,
        RateLimitError,
        APIConnectionError,
        APITimeoutError,
        APIError,
    ):
        return None

    if usage is not None:
        usage.add_from_response(
            response, model=settings.CHAT_MODEL_SIMPLE, kind="router"
        )

    raw = (response.choices[0].message.content or "").strip().lower()
    candidate = raw.replace("`", "").replace('"', "").split()
    if not candidate:
        return None
    label = candidate[0].strip(".,:")
    return label if label in _VALID_ROUTES else None


def privacy_safe_search_query(question: str) -> str:
    """Strip client/firm private cues before sending text to a search API."""
    cleaned = question.strip()
    cleaned = re.sub(
        r"\bour\s+client\s+[A-Za-z0-9&.\-]+\b",
        " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(
        r"\b(client|customer)\s+[A-Za-z0-9&.\-]+(?:\s+(?:pvt|ltd|limited|llp))?\b",
        " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(
        r"\b(turnover|invoice total|bank account|pan|gstin)\b.*$",
        " ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "latest public regulatory updates India"
