"""Round 3 answer-quality, grounding, and citation regressions."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.chat.answer import answer_firm_documents, answer_general_knowledge
from app.chat.answer_quality import (
    classify_source_label,
    has_empty_headings,
    is_thin_or_header_only,
)
from app.chat.citations import validate_claim_citations
from app.chat.orchestrate import answer_question
from app.chat.router import classify_query


def _completion(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=None,
    )


def _hit(**overrides) -> dict:
    base = {
        "document_id": 1,
        "relative_path": "guidance.pdf",
        "page_number": 2,
        "chunk_id": 10,
        "score": 0.91,
        "text": "ITC requires a valid tax invoice under section 16.",
    }
    base.update(overrides)
    return base


def test_empty_heading_detection():
    assert has_empty_headings("### Conditions\n\n### Exceptions\n")
    assert is_thin_or_header_only("### Conditions\n\n**Sources**: a.pdf")


def test_irrelevant_citation_dropped_keeps_valid():
    hits = [_hit()]
    answer = (
        "- Valid ITC needs invoice (guidance.pdf, p.2)\n"
        "- Unrelated bank circular (other.pdf, p.9)\n"
    )
    cleaned, warnings, supported = validate_claim_citations(answer, hits)
    assert "guidance.pdf, p.2" in cleaned
    assert "other.pdf" not in cleaned
    assert supported is True


def test_insufficient_not_grounded_when_hits_irrelevant():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "I do not know from the indexed firm documents."
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = True
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        result = answer_firm_documents(
            "What is our secret fee schedule?",
            [_hit(text="Random RBI press note about deposits.")],
        )
    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"
    assert result["sources"] == []


def test_firm_answer_grounded_only_with_valid_citation():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "ITC needs a tax invoice.\n"
        "- Possession of invoice (guidance.pdf, p.2)\n"
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        result = answer_firm_documents(
            "ITC conditions?",
            [_hit()],
        )
    assert result["grounded"] is True
    assert result["answer_source"] == "firm_documents"
    assert result["sources"]
    assert result["sources"][0]["page_number"] == 2


def test_thin_sources_only_answer_becomes_insufficient():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "GST invoice mein mandatory details yeh hone chahiye:\n\n"
        "**Sources**: guidance.pdf, p. 2\n"
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.CLAIM_CITATIONS_ENABLED = True
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        settings.ANSWER_QUALITY_VALIDATION_ENABLED = True
        result = answer_firm_documents("GST invoice mandatory details?", [_hit()])
    assert result["grounded"] is False
    assert result["answer_source"] == "insufficient_evidence"


def test_general_knowledge_never_firm_grounded():
    client = MagicMock()
    client.chat.completions.create.return_value = _completion(
        "Depreciation allocates cost over useful life."
    )
    with patch("app.chat.answer.settings") as settings, patch(
        "app.chat.answer.OpenAI", return_value=client
    ):
        settings.OPENAI_API_KEY = "test"
        settings.CHAT_MODEL = "gpt-4o-mini"
        settings.CHAT_MODEL_SIMPLE = "gpt-4o-mini"
        settings.LEGAL_VERIFIER_ENABLED = False
        settings.REPLY_LANGUAGE_MATCH_ENABLED = False
        settings.THRESHOLD_INJECT_ENABLED = False
        settings.TOPIC_CHECKLISTS_ENABLED = False
        result = answer_general_knowledge("What is depreciation?")
    assert result["grounded"] is False
    assert result["answer_source"] == "general_knowledge"


def test_classify_mixed():
    src, grounded = classify_source_label(
        route_source="firm_documents",
        grounded=True,
        answer="Firm fact.\n\n**General Knowledge** (not from firm documents): market fees vary.",
        has_firm_hits=True,
        has_web=False,
        firm_claims_supported=True,
    )
    assert src == "mixed"
    assert grounded is False


def test_followup_market_routes_general():
    history = [
        {"role": "user", "content": "What is our firm's audit fee structure?"},
        {
            "role": "assistant",
            "content": "The available firm documents do not establish the fee structure.",
        },
    ]
    assert (
        classify_query("What about the market average?", use_llm=False, history=history)
        == "general_knowledge"
    )


def test_multiturn_firm_then_market_labels():
    with patch("app.chat.orchestrate.classify_query") as classify, patch(
        "app.chat.orchestrate.search_chunks", return_value=[]
    ), patch(
        "app.chat.orchestrate.answer_firm_documents"
    ) as firm, patch(
        "app.chat.orchestrate.answer_general_knowledge"
    ) as gen, patch(
        "app.chat.orchestrate.is_firm_mandatory_phrase", return_value=False
    ):
        classify.side_effect = ["firm_documents", "general_knowledge"]
        firm.return_value = {
            "answer": "Not in firm docs.",
            "grounded": False,
            "model": "n/a",
            "sources": [],
            "answer_source": "insufficient_evidence",
            "answer_type": "insufficient_evidence",
        }
        gen.return_value = {
            "answer": "Market fees vary by size and risk.",
            "grounded": False,
            "model": "gpt",
            "sources": [],
            "answer_source": "general_knowledge",
            "answer_type": "general_knowledge",
        }
        t1 = answer_question("What is our firm's audit fee structure?")
        t2 = answer_question(
            "What about the market average?",
            history=[
                {"role": "user", "content": "What is our firm's audit fee structure?"},
                {"role": "assistant", "content": t1["answer"]},
            ],
        )
    assert t1["answer_source"] == "insufficient_evidence"
    assert t1["grounded"] is False
    assert t2["answer_source"] == "general_knowledge"
    assert t2["grounded"] is False


def test_gst_calc_50000_18():
    from app.chat.calc import try_calculate

    result = try_calculate("Calculate GST at 18% on 50000")
    assert result is not None
    assert result["ok"] is True
    assert result["result"] == "9000.00"
