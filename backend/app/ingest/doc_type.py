"""Classify document type from path heuristics (no re-embed required)."""

from __future__ import annotations

DOC_TYPES = (
    "statute",
    "rules",
    "guidance_note",
    "sample",
    "template",
    "other",
)


def classify_doc_type(relative_path: str) -> str:
    """Return a doc_type label from ``relative_path`` only."""
    path = (relative_path or "").replace("\\", "/").lower()
    name = path.rsplit("/", 1)[-1]

    if name.startswith("sample_") or "/sample" in path:
        return "sample"
    if any(
        token in path
        for token in (
            "draft mrl",
            "draft_mrl",
            "engagement letter",
            "template",
            "cbs commands",
        )
    ):
        return "template"
    if "guidance note" in path or "guidance_note" in path:
        return "guidance_note"
    if any(
        token in path
        for token in (
            "master_directions",
            "master directions",
            "/act",
            " act,",
            "act_",
            "companies act",
            "income-tax",
            "income_tax",
            "cgst",
            "sgst",
            "igst",
        )
    ):
        # Prefer rules for CGST Rules-like names
        if "regulation" in path or "rules" in path or "rule" in name:
            return "rules"
        return "statute"
    if "regulation" in path or "/rules" in path or "rules," in path:
        return "rules"
    return "other"
