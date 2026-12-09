"""Rasterize PDF pages and OCR the visible text.

Rendering each page to an image guarantees that the text handed to an agent
matches what a human sees, which also removes image-only or overlapping hidden
content that structural scrubbing cannot reach.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from shielded_markitdown.exceptions import MissingOptionalDependencyError


def render_pages(source: Path, dpi: int) -> list[bytes]:
    try:
        import pymupdf
    except ImportError as error:
        raise MissingOptionalDependencyError(
            "Install the 'shielded-markitdown[pdf]' extra to rasterize PDFs."
        ) from error

    document: Any = pymupdf.open(str(source))  # type: ignore[no-untyped-call]
    try:
        images: list[bytes] = []
        for page in document:
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            images.append(pixmap.tobytes("png"))
        return images
    finally:
        document.close()


def ocr_pages(page_images: Sequence[bytes]) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as error:
        raise MissingOptionalDependencyError(
            "Install the 'shielded-markitdown[ocr]' extra and the system "
            "'tesseract' binary to OCR rasterized PDFs."
        ) from error

    texts: list[str] = []
    for image_bytes in page_images:
        with Image.open(io.BytesIO(image_bytes)) as image:
            texts.append(pytesseract.image_to_string(image))
    return "\n\n".join(texts).strip()


def rasterize_pdf_to_text(source: Path, dpi: int) -> str:
    return ocr_pages(render_pages(source, dpi))
