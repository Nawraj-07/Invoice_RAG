"""Each turn keeps its own answer_source / grounded (R2-9)."""

from __future__ import annotations

from unittest.mock import patch

from app.chat.orchestrate import answer_question


def test_sequential_turns_have_independent_labels():
    with patch("app.chat.orchestrate.classify_query") as classify, patch(
        "app.chat.orchestrate.search_chunks", return_value=[]
    ), patch(
        "app.chat.orchestrate.answer_conversational"
    ) as conv, patch(
        "app.chat.orchestrate.answer_general_knowledge"
    ) as gen:
        classify.side_effect = ["conversational", "general_knowledge"]
        conv.return_value = {
            "answer": "Hello",
            "grounded": False,
            "model": "n/a",
            "sources": [],
            "answer_source": "conversational",
            "answer_type": "conversational",
        }
        gen.return_value = {
            "answer": "Photosynthesis…",
            "grounded": False,
            "model": "gpt",
            "sources": [],
            "answer_source": "general_knowledge",
            "answer_type": "general_knowledge",
        }

        t1 = answer_question("Hello")
        t2 = answer_question(
            "What is photosynthesis?",
            history=[
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Hello"},
            ],
        )

    assert t1["answer_source"] == "conversational"
    assert t2["answer_source"] == "general_knowledge"
    assert t1["grounded"] is False
    assert t2["grounded"] is False
