from app.chat.citations import validate_claim_citations


def test_drops_bad_page_citation():
    hits = [
        {
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "page_number": 1,
            # Include vendor token so claim-relevance can pass for the good cite.
            "text": "Vendor HANS I TECH Total 295000",
        }
    ]
    answer = (
        "- Vendor is HANS (sample_bot_hans_sumitron.pdf, p.1)\n"
        "- Fake claim (sample_bot_hans_sumitron.pdf, p.99)\n"
    )
    cleaned, warnings, supported = validate_claim_citations(
        answer, hits, enabled=True
    )
    assert "p.1" in cleaned
    assert "p.99" not in cleaned
    assert any("bad_citation" in w for w in warnings)
    assert supported is True


def test_keeps_uncited_bullets_by_default():
    hits = [
        {
            "relative_path": "a.pdf",
            "page_number": 2,
            "text": "x",
        }
    ]
    answer = "- Uncited claim about GST\nIntro sentence stays.\n"
    cleaned, warnings, supported = validate_claim_citations(
        answer, hits, enabled=True
    )
    assert "Uncited claim" in cleaned
    assert "Intro sentence stays." in cleaned
    assert "uncited_bullet_kept" in warnings
