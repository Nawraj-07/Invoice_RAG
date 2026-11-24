"""Language detection / translation helpers (R2-2)."""

from __future__ import annotations

from app.chat.language import detect_language, needs_english_retrieval_query


def test_detect_english():
    assert detect_language("What are the ITC conditions under GST?") == "en"


def test_detect_hindi_devanagari():
    assert (
        detect_language("वैधानिक लेखा परीक्षक की नियुक्ति प्रक्रिया क्या है?")
        == "hi"
    )


def test_detect_hinglish():
    assert (
        detect_language(
            "Hamare documents ke hisaab se tax audit kab applicable hota hai?"
        )
        == "hinglish"
    )


def test_needs_english_retrieval_for_non_english():
    assert needs_english_retrieval_query("tax audit kab hota hai") is True
    assert needs_english_retrieval_query("Explain GST invoice fields") is False
