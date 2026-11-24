from app.chat.answer import abstention_message
from app.core import config


def test_abstention_hinglish(monkeypatch):
    monkeypatch.setattr(config.settings, "REPLY_LANGUAGE_MATCH_ENABLED", True)
    msg = abstention_message("Hamare documents mein yeh kahan hai?")
    assert "nahi mili" in msg.lower() or "firm" in msg.lower()


def test_abstention_hindi(monkeypatch):
    monkeypatch.setattr(config.settings, "REPLY_LANGUAGE_MATCH_ENABLED", True)
    msg = abstention_message("दस्तावेज़ में यह कहाँ है?")
    assert "दस्तावेज़" in msg or "नहीं" in msg


def test_abstention_english_when_flag_off(monkeypatch):
    monkeypatch.setattr(config.settings, "REPLY_LANGUAGE_MATCH_ENABLED", False)
    msg = abstention_message("दस्तावेज़ में यह कहाँ है?")
    assert "indexed firm documents" in msg.lower()
