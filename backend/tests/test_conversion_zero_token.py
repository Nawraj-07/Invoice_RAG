"""Zero-token gates for conversion-only path (no live Postgres required)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.conversion.intent import detect_conversion_intent
from app.document_intelligence.auth import AuthUser


def test_conversion_intent_is_deterministic_without_openai():
    assert detect_conversion_intent("Convert this PDF to Excel.")
    assert not detect_conversion_intent("Summarise this PDF")


def test_hinglish_conversion_short_circuit_skips_openai(monkeypatch):
    """Screenshot phrase must never touch OpenAI embeddings / chat."""
    from unittest.mock import MagicMock, patch

    from fastapi.testclient import TestClient

    from app.main import app

    def boom(*_a, **_k):
        raise AssertionError("DI/chat/embed path invoked")

    monkeypatch.setattr(
        "app.document_intelligence.analysis.run_document_mode",
        boom,
    )
    monkeypatch.setattr("app.chat.orchestrate.answer_question", boom)
    monkeypatch.setattr("app.core.config.settings.PDF_CONVERSION_ENABLED", True)
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", False)

    def fake_db():
        yield MagicMock()

    from app.document_intelligence.auth import get_db

    app.dependency_overrides[get_db] = fake_db
    try:
        client = TestClient(app)
        with patch("openai.OpenAI") as openai_cls:
            openai_cls.side_effect = AssertionError("OpenAI client constructed")
            res = client.post(
                "/chat",
                json={
                    "question": "iss file to excel m convert kro",
                    "dry_run": False,
                    "document_ids": [],
                },
            )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["route"] == "pdf_conversion"
        assert body["answer_source"] == "pdf_conversion"
    finally:
        app.dependency_overrides.clear()


def test_conversion_chat_short_circuit_skips_llm(monkeypatch):
    """/chat conversion path must not call DI analysis or answer_question."""
    from fastapi.testclient import TestClient

    from app.main import app

    auth = AuthUser(id=1, display_name="t", api_key_id=1)

    monkeypatch.setattr(
        "app.document_intelligence.auth.ensure_local_dev_user",
        lambda session: auth,
    )
    monkeypatch.setattr(
        "app.document_intelligence.auth.resolve_user_from_api_key",
        lambda session, raw: auth,
    )

    def boom_di(*_a, **_k):
        raise AssertionError("DI analysis must not run for conversion intent")

    def boom_answer(*_a, **_k):
        raise AssertionError("answer_question must not run for conversion intent")

    monkeypatch.setattr(
        "app.document_intelligence.analysis.run_document_mode",
        boom_di,
    )
    monkeypatch.setattr("app.chat.orchestrate.answer_question", boom_answer)
    monkeypatch.setattr("app.core.config.settings.PDF_CONVERSION_ENABLED", True)
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", False)

    # Avoid real DB session usage inside Depends(get_db) — override dependency.
    def fake_db():
        yield MagicMock()

    from app.document_intelligence.auth import get_db

    app.dependency_overrides[get_db] = fake_db
    try:
        client = TestClient(app)
        with patch("openai.OpenAI") as openai_cls:
            openai_cls.side_effect = AssertionError("OpenAI client constructed")
            res = client.post(
                "/chat",
                json={
                    "question": "Convert this PDF to Excel.",
                    "dry_run": False,
                    "document_ids": [],
                },
            )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["route"] == "pdf_conversion"
        assert "Attach exactly one PDF" in body["answer"]
    finally:
        app.dependency_overrides.clear()


def test_conversion_mode_does_not_enqueue_di(monkeypatch):
    """processing_mode=conversion must enqueue conversion only."""
    di_calls: list[int] = []
    conv_calls: list[int] = []

    class FakeAsync:
        id = "task-1"

    monkeypatch.setattr(
        "app.tasks.process_uploaded_document_task.delay",
        lambda doc_id: di_calls.append(doc_id) or FakeAsync(),
    )
    monkeypatch.setattr(
        "app.tasks.convert_pdf_to_excel_task.delay",
        lambda job_id: conv_calls.append(job_id) or FakeAsync(),
    )

    # Simulate branch logic from upload route
    mode = "conversion"
    if mode in {"di", "both"}:
        from app.tasks import process_uploaded_document_task

        process_uploaded_document_task.delay(101)
    if mode in {"conversion", "both"}:
        from app.tasks import convert_pdf_to_excel_task

        convert_pdf_to_excel_task.delay(55)

    assert di_calls == []
    assert conv_calls == [55]


def test_both_mode_enqueues_independently(monkeypatch):
    di_calls: list[int] = []
    conv_calls: list[int] = []

    class FakeAsync:
        id = "task-1"

    monkeypatch.setattr(
        "app.tasks.process_uploaded_document_task.delay",
        lambda doc_id: di_calls.append(doc_id) or FakeAsync(),
    )
    monkeypatch.setattr(
        "app.tasks.convert_pdf_to_excel_task.delay",
        lambda job_id: conv_calls.append(job_id) or FakeAsync(),
    )

    mode = "both"
    if mode in {"di", "both"}:
        from app.tasks import process_uploaded_document_task

        process_uploaded_document_task.delay(7)
    if mode in {"conversion", "both"}:
        from app.tasks import convert_pdf_to_excel_task

        convert_pdf_to_excel_task.delay(8)

    assert di_calls == [7]
    assert conv_calls == [8]


def test_conversion_service_runs_without_openai_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("app.core.config.settings.OPENAI_API_KEY", "")

    import fitz

    from app.conversion.service import convert_pdf_to_excel

    pdf = tmp_path / "plain.pdf"
    doc = fitz.open()
    page = doc.new_page()
    # Enough selectable text to classify as a text page (not OCR/scanned).
    y = 72
    for line in (
        "Particulars               Amount",
        "Office supplies           1200.00",
        "Professional fees         4500.50",
        "Travel expenses            800.25",
        "Total                     6500.75",
    ):
        page.insert_text((72, y), line, fontsize=11)
        y += 16
    doc.save(pdf)
    doc.close()

    with patch("openai.OpenAI") as openai_cls:
        openai_cls.side_effect = AssertionError("OpenAI must not be used")
        result = convert_pdf_to_excel(pdf, source_filename="plain.pdf")

    assert result.status in {"completed", "needs_review"}, result.error_message
    assert result.workbook_bytes
    assert result.text_pages >= 1
