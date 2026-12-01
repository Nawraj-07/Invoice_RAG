"""Deterministic multilingual conversion intent — no OpenAI."""

from app.conversion.intent import (
    detect_conversion_intent,
    detect_conversion_intent_detail,
    supported_intent_languages,
)


def test_supported_languages_documented():
    langs = supported_intent_languages()
    assert "en" in langs
    assert "hi" in langs
    assert "hi-Latn" in langs
    assert "es" in langs
    assert "fr" in langs
    assert "ar" in langs


def test_english_conversion_phrases():
    assert detect_conversion_intent("Convert this PDF to Excel.")
    assert detect_conversion_intent("Convert this file into XLSX.")
    assert detect_conversion_intent("Make an Excel file from this PDF.")
    assert detect_conversion_intent("Extract this PDF into a spreadsheet.")
    assert detect_conversion_intent("Change this PDF into Excel.")
    assert detect_conversion_intent("Please export this statement to Excel.")
    assert detect_conversion_intent("extract all tables from this pdf")
    assert detect_conversion_intent("pdf to excel please")


def test_hinglish_and_screenshot_phrase():
    assert detect_conversion_intent("iss file to excel m convert kro")
    assert detect_conversion_intent("iss file to xcel m convert kro")
    assert detect_conversion_intent("Iss file ko Excel mein convert kro.")
    assert detect_conversion_intent("Is PDF ko Excel mein badal do")
    assert detect_conversion_intent("Is file ko Excel me convert karo")
    assert detect_conversion_intent("PDF se Excel bana do")
    assert detect_conversion_intent("Ye PDF Excel mein chahiye")
    assert detect_conversion_intent("Isko Excel sheet mein nikal do")
    assert detect_conversion_intent("Bank statement ko Excel mein convert kar do")
    assert detect_conversion_intent("Iss file ko xlsx bana do")
    assert detect_conversion_intent("Is PDF ka Excel bana ke do")
    assert detect_conversion_intent(
        "Is PDF ko Excel mein convert karke total bhi batao"
    )


def test_hindi_devanagari_conversion_phrases():
    assert detect_conversion_intent("इस PDF को Excel में बदल दो।")
    assert detect_conversion_intent("इस फाइल को Excel में कन्वर्ट करो।")
    assert detect_conversion_intent("इस PDF से Excel बना दो।")
    assert detect_conversion_intent("इस दस्तावेज़ को Excel में निकाल दो।")
    assert detect_conversion_intent("मुझे इस PDF की Excel फाइल चाहिए।")


def test_spanish_french_arabic_phrases():
    assert detect_conversion_intent("Haz este PDF a Excel")
    assert detect_conversion_intent("Convertir este PDF a Excel")
    assert detect_conversion_intent("Convertir ce PDF en Excel")
    assert detect_conversion_intent("Exporter ce PDF en Excel")
    assert detect_conversion_intent("حوّل ملف PDF إلى Excel")


def test_rejects_ordinary_document_questions():
    assert not detect_conversion_intent("Summarise this PDF")
    assert not detect_conversion_intent("What is written in this PDF?")
    assert not detect_conversion_intent("Explain the closing balance")
    assert not detect_conversion_intent("Summarize this PDF")
    assert not detect_conversion_intent("What is Excel used for?")
    assert not detect_conversion_intent("What is in this document?")
    assert not detect_conversion_intent("Analyse the GST return")
    assert not detect_conversion_intent("Compare these two invoices")
    assert not detect_conversion_intent("Explain the risk in this agreement")
    assert not detect_conversion_intent("Explain the balance sheet in this PDF")
    assert not detect_conversion_intent("Is PDF mein kya likha hai?")


def test_empty_and_noise():
    assert not detect_conversion_intent("")
    assert not detect_conversion_intent("hello")


def test_intent_detail_exposes_language():
    m = detect_conversion_intent_detail("इस PDF को Excel में बदल दो।")
    assert m.matched is True
    assert m.language == "hi"
    m2 = detect_conversion_intent_detail("Haz este PDF a Excel")
    assert m2.matched is True
    assert m2.language == "es"
