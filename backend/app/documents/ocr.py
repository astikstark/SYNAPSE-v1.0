from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


@dataclass
class OCRResult:
    text: str
    engine: str
    success: bool
    error: str | None = None


def extract_text_from_image_bytes(image_bytes: bytes) -> OCRResult:
    """Extract text from image bytes using Tesseract OCR via pytesseract."""
    try:
        import pytesseract

        img = Image.open(io.BytesIO(image_bytes))
        text = pytesseract.image_to_string(img).strip()
        return OCRResult(text=text, engine="pytesseract", success=True)
    except Exception as exc:
        return OCRResult(
            text="",
            engine="pytesseract",
            success=False,
            error=f"OCR unavailable or failed ({exc})",
        )


def extract_text_from_image_file(path: str | Path) -> OCRResult:
    p = Path(path)
    if not p.exists():
        return OCRResult(text="", engine="pytesseract", success=False, error=f"File not found: {p}")
    return extract_text_from_image_bytes(p.read_bytes())
