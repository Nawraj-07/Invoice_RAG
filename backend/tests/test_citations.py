from app.chat.citations import validate_claim_citations


def test_drops_bad_page_citation():
    hits = [
        {
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "page_number": 1,
            "text": "Total 295000",
        }
    ]
    answer = (
        "- Vendor is HANS (sample_bot_hans_sumitron.pdf, p.1)\n"
        "- Fake claim (sample_bot_hans_sumitron.pdf, p.99)\n"
    )
    cleaned, warnings = validate_claim_citations(answer, hits, enabled=True)
    assert "p.1" in cleaned
    assert "p.99" not in cleaned
    assert any("bad_citation" in w for w in warnings)


def test_drops_uncited_bullets():
    hits = [
        {
            "relative_path": "a.pdf",
            "page_number": 2,
            "text": "x",
        }
    ]
    answer = "- Uncited claim about GST\nIntro sentence stays.\n"
    cleaned, warnings = validate_claim_citations(answer, hits, enabled=True)
    assert "Uncited claim" not in cleaned
    assert "Intro sentence stays." in cleaned
    assert "dropped_uncited_bullet" in warnings
