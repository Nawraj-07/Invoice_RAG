"""OCR helpers — PaddleOCR when enabled, with graceful fallback."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_OCR_ENGINE = None


def _get_ocr():
    global _OCR_ENGINE
    if _OCR_ENGINE is not None:
        return _OCR_ENGINE
    try:
        from paddleocr import PaddleOCR

        _OCR_ENGINE = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
        return _OCR_ENGINE
    except Exception as exc:  # noqa: BLE001
        logger.warning("PaddleOCR unavailable: %s", exc)
        _OCR_ENGINE = False
        return None


def ocr_image_file(path: Path) -> str:
    engine = _get_ocr()
    if not engine:
        return _pillow_stub_note(path)
    try:
        result = engine.ocr(str(path), cls=True)
        return _lines_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed for %s: %s", path, exc)
        return ""


def ocr_image_bytes(data: bytes) -> str:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
        tmp.write(data)
        tmp.flush()
        return ocr_image_file(Path(tmp.name))


def _lines_from_result(result) -> str:
    lines: list[str] = []
    if not result:
        return ""
    for block in result:
        if not block:
            continue
        for item in block:
            try:
                text = item[1][0]
            except (IndexError, TypeError):
                continue
            if text:
                lines.append(str(text))
    return "\n".join(lines)


def _pillow_stub_note(path: Path) -> str:
    """When PaddleOCR is not installed, still verify image opens."""
    try:
        from PIL import Image

        with Image.open(path) as img:
            img.verify()
    except Exception:  # noqa: BLE001
        pass
    return ""
