"""D8.2 — vision ask path unit tests (OpenAI mocked)."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

from app.document_intelligence.vision import answer_from_images, is_image_document


def _tiny_jpeg(path) -> None:
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), (10, 20, 30)).save(buf, format="JPEG")
    path.write_bytes(buf.getvalue())


def test_answer_from_images_sends_image_url_not_filename_only(tmp_path):
    img_path = tmp_path / "inv.jpg"
    _tiny_jpeg(img_path)

    doc = SimpleNamespace(
        id=5,
        mime_type="image/jpeg",
        original_filename="inv.jpg",
        stored_path=str(img_path),
    )
    session = MagicMock()
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    fake_resp = MagicMock()
    fake_resp.choices = [
        SimpleNamespace(
            message=SimpleNamespace(
                content="The invoice number on inv.jpg is INV-42."
            )
        )
    ]

    with (
        patch(
            "app.document_intelligence.vision.resolve_stored_path",
            return_value=img_path,
        ),
        patch("app.document_intelligence.vision._client") as client_factory,
        patch("app.core.config.settings.OPENAI_API_KEY", "sk-test"),
        patch("app.core.config.settings.VISION_MODEL", "gpt-4o-mini"),
    ):
        client = MagicMock()
        client.chat.completions.create.return_value = fake_resp
        client_factory.return_value = client

        result = answer_from_images(
            session,
            question="What is the invoice number?",
            documents=[doc],
            mode="ask",
        )

        call_kwargs = client.chat.completions.create.call_args.kwargs
        user_content = call_kwargs["messages"][1]["content"]
        assert any(part.get("type") == "image_url" for part in user_content)
        image_parts = [p for p in user_content if p.get("type") == "image_url"]
        assert image_parts[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
        assert result["vision_used"] is True
        assert "INV-42" in result["answer"]
        assert result["sources"][0]["path"] == "inv.jpg"


def test_answer_from_images_multiple_referenced(tmp_path):
    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    Image.new("RGB", (20, 20), (1, 2, 3)).save(a, format="PNG")
    Image.new("RGB", (20, 20), (4, 5, 6)).save(b, format="PNG")

    docs = [
        SimpleNamespace(
            id=1,
            mime_type="image/png",
            original_filename="a.png",
            stored_path=str(a),
        ),
        SimpleNamespace(
            id=2,
            mime_type="image/png",
            original_filename="b.png",
            stored_path=str(b),
        ),
    ]
    session = MagicMock()
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    fake_resp = MagicMock()
    fake_resp.choices = [
        SimpleNamespace(
            message=SimpleNamespace(
                content="a.png shows Total 100; b.png shows Total 250."
            )
        )
    ]

    def _resolve(p):
        return tmp_path / (__import__("pathlib").Path(p).name)

    with (
        patch(
            "app.document_intelligence.vision.resolve_stored_path",
            side_effect=lambda p: tmp_path / __import__("pathlib").Path(p).name,
        ),
        patch("app.document_intelligence.vision._client") as client_factory,
        patch("app.core.config.settings.OPENAI_API_KEY", "sk-test"),
    ):
        client = MagicMock()
        client.chat.completions.create.return_value = fake_resp
        client_factory.return_value = client
        result = answer_from_images(
            session,
            question="Compare totals",
            documents=docs,
            mode="ask",
        )
        assert len(result["sources"]) == 2
        assert "a.png" in result["answer"] and "b.png" in result["answer"]


def test_unreadable_image_honest_limitation(tmp_path):
    blur = tmp_path / "blur.jpg"
    _tiny_jpeg(blur)
    doc = SimpleNamespace(
        id=9,
        mime_type="image/jpeg",
        original_filename="blur.jpg",
        stored_path=str(blur),
    )
    session = MagicMock()
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    fake_resp = MagicMock()
    fake_resp.choices = [
        SimpleNamespace(
            message=SimpleNamespace(
                content=(
                    "The image quality in blur.jpg is too low to reliably read "
                    "an invoice number. I cannot invent a value."
                )
            )
        )
    ]

    with (
        patch(
            "app.document_intelligence.vision.resolve_stored_path",
            return_value=blur,
        ),
        patch("app.document_intelligence.vision._client") as client_factory,
        patch("app.core.config.settings.OPENAI_API_KEY", "sk-test"),
    ):
        client = MagicMock()
        client.chat.completions.create.return_value = fake_resp
        client_factory.return_value = client
        result = answer_from_images(
            session,
            question="What is the invoice number?",
            documents=[doc],
        )
        assert "cannot invent" in result["answer"].lower() or "too low" in result["answer"].lower()
        assert result["grounded"] is True


def test_is_image_document_webp():
    doc = SimpleNamespace(mime_type="image/webp", original_filename="x.webp")
    assert is_image_document(doc) is True
