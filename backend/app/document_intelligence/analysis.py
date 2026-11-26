"""Summarise / analyse / compare / risk modes for uploaded documents."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from openai import OpenAI
from sqlalchemy.orm import Session

from app.core.config import settings
from app.document_intelligence.retrieve_uploads import search_upload_chunks
from app.document_intelligence.vision import answer_from_images, is_image_document
from app.models.uploaded_document import UploadedDocument, UploadedDocumentPage


def _client() -> OpenAI:
    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=120.0)


def _doc_meta(session: Session, doc_ids: list[int]) -> dict[int, UploadedDocument]:
    rows = (
        session.query(UploadedDocument)
        .filter(UploadedDocument.id.in_(doc_ids))
        .all()
    )
    return {r.id: r for r in rows}


def _page_text(session: Session, doc_id: int, *, max_chars: int = 12000) -> str:
    pages = (
        session.query(UploadedDocumentPage)
        .filter(UploadedDocumentPage.uploaded_document_id == doc_id)
        .order_by(UploadedDocumentPage.page_number)
        .all()
    )
    parts = [f"[Page {p.page_number}]\n{p.text}" for p in pages if p.text]
    blob = "\n\n".join(parts)
    return blob[:max_chars]


_MONEY_RE = re.compile(
    r"(?<![A-Za-z])(?:Rs\.?|INR|₹)?\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
)


def extract_amounts(text: str) -> list[Decimal]:
    amounts: list[Decimal] = []
    for match in _MONEY_RE.finditer(text or ""):
        raw = match.group(1).replace(",", "")
        try:
            amounts.append(Decimal(raw))
        except InvalidOperation:
            continue
    return amounts


def compute_financial_metrics(texts: list[str]) -> dict[str, Any]:
    """Python/Decimal calculations — LLM must not invent these values."""
    all_amounts: list[Decimal] = []
    for t in texts:
        all_amounts.extend(extract_amounts(t))
    if not all_amounts:
        return {
            "amount_count": 0,
            "sum": "0",
            "min": None,
            "max": None,
            "mean": None,
        }
    total = sum(all_amounts, Decimal("0"))
    return {
        "amount_count": len(all_amounts),
        "sum": str(total),
        "min": str(min(all_amounts)),
        "max": str(max(all_amounts)),
        "mean": str((total / Decimal(len(all_amounts))).quantize(Decimal("0.01"))),
        "sample_amounts": [str(a) for a in all_amounts[:20]],
    }


def _llm_interpret(system: str, user: str) -> str:
    if not settings.OPENAI_API_KEY:
        return user[:2000]
    resp = _client().chat.completions.create(
        model=settings.CHAT_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    return (resp.choices[0].message.content or "").strip()


def _vision_question_for_mode(mode: str, question: str) -> str:
    q = (question or "").strip()
    if q:
        return q
    defaults = {
        "summarise": "Summarise the key information visible in the attached image(s).",
        "analyse": "Analyse financial figures and notable fields visible in the image(s).",
        "compare": "Compare the attached images and highlight differences.",
        "risk": "Identify risks, discrepancies, or unclear fields in the image(s).",
        "ask": "Describe the key readable information in the attached image(s).",
    }
    return defaults.get(mode, defaults["ask"])


def run_document_mode(
    session: Session,
    *,
    mode: str,
    question: str,
    document_ids: list[int],
    owner_user_id: int,
    client_id: int | None = None,
    conversation_id: str | None = None,
) -> dict:
    meta = _doc_meta(session, document_ids)
    mode = (mode or "ask").lower()

    image_docs = [
        meta[did]
        for did in document_ids
        if did in meta and is_image_document(meta[did])
    ]
    text_ids = [
        did
        for did in document_ids
        if did in meta and not is_image_document(meta[did])
    ]

    # Image-only: multimodal vision path (not OCR/text RAG alone).
    if image_docs and not text_ids:
        return answer_from_images(
            session,
            question=_vision_question_for_mode(mode, question),
            documents=image_docs,
            mode=mode,
        )

    search_ids = text_ids or document_ids
    hits = search_upload_chunks(
        question if mode == "ask" else (question or "key facts totals discrepancies"),
        document_ids=search_ids,
        owner_user_id=owner_user_id,
        limit=8,
        client_id=client_id,
        conversation_id=conversation_id,
    )
    sources = []
    for h in hits:
        doc = meta.get(h["uploaded_document_id"])
        sources.append(
            {
                "document_id": h["uploaded_document_id"],
                "path": h.get("filename") or (doc.original_filename if doc else ""),
                "page": h["page_number"],
                "score": h.get("score"),
                "snippet": (h.get("text") or "")[:300],
            }
        )

    context = "\n\n".join(
        f"[{h.get('filename') or 'doc'} p.{h['page_number']}] {h.get('text')}"
        for h in hits
    )

    calc: dict[str, Any] | None = None
    warnings: list[str] = []
    vision_used = False
    vision_model: str | None = None
    vision_answer = ""

    # Mixed PDF/Office + image: vision for images, text RAG for the rest.
    if image_docs:
        vision_result = answer_from_images(
            session,
            question=_vision_question_for_mode(mode, question),
            documents=image_docs,
            mode=mode,
        )
        vision_used = True
        vision_model = vision_result.get("vision_model")
        vision_answer = vision_result.get("answer") or ""
        sources.extend(vision_result.get("sources") or [])
        warnings.extend(vision_result.get("warnings") or [])

    if mode == "summarise":
        sections = []
        for did in text_ids:
            sections.append(
                f"### {meta[did].original_filename if did in meta else did}\n"
                f"{_page_text(session, did, max_chars=8000)}"
            )
        answer = _llm_interpret(
            "You summarise professional accounting documents. "
            "Use only provided text. Cite filename and page numbers. Never invent figures.",
            f"Question: {question}\n\nDocuments:\n" + "\n\n".join(sections),
        )
    elif mode == "analyse":
        texts = [_page_text(session, did) for did in text_ids]
        calc = compute_financial_metrics(texts)
        answer = _llm_interpret(
            "You interpret Python-calculated financial metrics. "
            "Do not recompute or invent numbers; only explain the provided metrics "
            "and cite document sources.",
            f"Question: {question}\n\nCalculated metrics (authoritative):\n"
            f"{json.dumps(calc, indent=2)}\n\nContext:\n{context}",
        )
    elif mode == "compare":
        if len(document_ids) < 2:
            raise ValueError("Compare mode requires at least two documents.")
        blocks = []
        for did in text_ids:
            name = meta[did].original_filename if did in meta else str(did)
            blocks.append(f"===== {name} =====\n{_page_text(session, did, max_chars=6000)}")
        answer = _llm_interpret(
            "Compare the documents. Align comparable fields. "
            "Cite filename and page for each claim. Do not invent values.",
            f"Question: {question}\n\n" + "\n\n".join(blocks),
        ) if blocks else ""
    elif mode == "risk":
        texts = [_page_text(session, did) for did in text_ids]
        calc = compute_financial_metrics(texts)
        rules = []
        amounts = [Decimal(x) for x in calc.get("sample_amounts") or []]
        if amounts and max(amounts) > 0 and min(amounts) == 0:
            rules.append("Zero amount present alongside non-zero amounts.")
        if calc.get("amount_count", 0) == 0:
            rules.append("No numeric amounts detected — manual review needed.")
        answer = _llm_interpret(
            "Identify risks and discrepancies. Prefer rule findings and calculated "
            "metrics. Cite sources. Do not invent amounts.",
            f"Question: {question}\n\nRule findings:\n{json.dumps(rules)}\n\n"
            f"Metrics:\n{json.dumps(calc)}\n\nContext:\n{context}",
        )
    else:  # ask
        answer = _llm_interpret(
            "Answer using only the provided uploaded-document excerpts. "
            "Cite filename and page. If evidence is missing, say so.",
            f"Question: {question}\n\nExcerpts:\n{context or '(no hits)'}",
        ) if text_ids else ""

    if vision_answer and answer:
        answer = (
            f"### From text documents\n{answer}\n\n"
            f"### From image attachments\n{vision_answer}"
        )
    elif vision_answer:
        answer = vision_answer

    if not sources and not vision_used:
        warnings.append("No matching uploaded-document evidence found.")

    result: dict[str, Any] = {
        "answer": answer,
        "answer_source": "uploaded_documents",
        "mode": mode,
        "sources": sources,
        "grounded": bool(sources) and bool(answer),
        "calculation": calc,
        "warnings": warnings,
    }
    if vision_used:
        result["vision_used"] = True
        result["vision_model"] = vision_model
    return result
