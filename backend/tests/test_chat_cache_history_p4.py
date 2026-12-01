"""P4: chat answer cache must not collide across conversation histories."""

from __future__ import annotations

from app.chat.cache import _history_fingerprint, cache_key


def test_cache_key_differs_when_history_differs():
    q = "Section 16?"
    gst = [
        {"role": "user", "content": "Explain CGST Section 16 ITC."},
        {"role": "assistant", "content": "ITC eligibility."},
    ]
    form16 = [
        {"role": "user", "content": "How do I download Form 16?"},
        {"role": "assistant", "content": "TRACES Form 16."},
    ]
    k_gst = cache_key(q, history=gst)
    k_form = cache_key(q, history=form16)
    k_empty = cache_key(q, history=[])
    assert k_gst != k_form
    assert k_gst != k_empty
    assert k_gst.startswith("ca_agent:chat:v2:")


def test_cache_key_includes_conversation_id():
    q = "What about blocked credits?"
    a = cache_key(q, conversation_id="aaa")
    b = cache_key(q, conversation_id="bbb")
    assert a != b


def test_history_fingerprint_stable():
    hist = [{"role": "user", "content": "Hello"}, {"role": "assistant", "content": "Hi"}]
    assert _history_fingerprint(hist) == _history_fingerprint(list(hist))
    assert _history_fingerprint(hist) != _history_fingerprint(hist + [{"role": "user", "content": "More"}])
