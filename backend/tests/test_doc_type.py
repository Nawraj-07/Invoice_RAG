from app.ingest.doc_type import classify_doc_type


def test_sample_path():
    assert classify_doc_type("sample_bot_hans_sumitron.pdf") == "sample"


def test_guidance_note():
    assert (
        classify_doc_type("raw/Rag/Guidance Note_Audit of Banks_2026.pdf")
        == "guidance_note"
    )


def test_master_direction_statute():
    assert (
        classify_doc_type(
            "raw/rbi_downloads/Notifications/Master_Directions/246MD.PDF"
        )
        == "statute"
    )


def test_template_engagement():
    assert (
        classify_doc_type("raw/Rag/Draft Audit Engagement Letter.pdf")
        == "template"
    )
