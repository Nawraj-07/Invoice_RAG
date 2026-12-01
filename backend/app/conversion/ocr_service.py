"""Tesseract OCR for scanned PDF pages — returns words with bounding boxes."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    conf: float


@dataclass
class OcrPageResult:
    page_number: int
    words: list[OcrWord]
    mean_confidence: float
    engine: str
    warnings: list[str]


def configure_tesseract() -> None:
    cmd = (settings.TESSERACT_CMD or "").strip()
    if not cmd:
        return
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not set TESSERACT_CMD: %s", exc)


def render_page_png(path: Path, page_number: int, *, dpi: int | None = None) -> bytes:
    import fitz

    dpi = dpi or settings.CONVERSION_OCR_DPI
    doc = fitz.open(path)
    try:
        page = doc.load_page(page_number - 1)
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png")
    finally:
        doc.close()


def ocr_page_words(path: Path, page_number: int) -> OcrPageResult:
    """OCR one page; never calls OpenAI."""
    configure_tesseract()
    warnings: list[str] = []
    try:
        import pytesseract
        from PIL import Image
        import io
    except Exception as exc:  # noqa: BLE001
        return OcrPageResult(
            page_number=page_number,
            words=[],
            mean_confidence=0.0,
            engine="unavailable",
            warnings=[f"OCR dependencies missing: {exc}"],
        )

    try:
        png = render_page_png(path, page_number)
        img = Image.open(io.BytesIO(png))
        # Orientation hint when OSD available
        try:
            osd = pytesseract.image_to_osd(img)
            for line in osd.splitlines():
                if "Rotate:" in line:
                    angle = int(line.split(":")[-1].strip())
                    if angle and angle % 360 != 0:
                        img = img.rotate(-angle, expand=True)
                        warnings.append(f"Rotated page by {angle} degrees.")
                    break
        except Exception:  # noqa: BLE001
            pass

        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        words: list[OcrWord] = []
        confs: list[float] = []
        n = len(data.get("text") or [])
        for i in range(n):
            text = (data["text"][i] or "").strip()
            if not text:
                continue
            try:
                conf = float(data["conf"][i])
            except (TypeError, ValueError):
                conf = -1.0
            if conf < 0:
                continue
            words.append(
                OcrWord(
                    text=text,
                    left=int(data["left"][i]),
                    top=int(data["top"][i]),
                    width=int(data["width"][i]),
                    height=int(data["height"][i]),
                    conf=conf,
                )
            )
            confs.append(conf)
        mean = sum(confs) / len(confs) if confs else 0.0
        if mean and mean < 60:
            warnings.append(f"Low OCR confidence on page {page_number} (mean {mean:.0f}).")
        return OcrPageResult(
            page_number=page_number,
            words=words,
            mean_confidence=mean,
            engine="tesseract",
            warnings=warnings,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed page %s: %s", page_number, exc)
        return OcrPageResult(
            page_number=page_number,
            words=[],
            mean_confidence=0.0,
            engine="tesseract",
            warnings=[f"OCR failed: {exc}"],
        )
