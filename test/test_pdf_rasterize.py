import shutil
from pathlib import Path

import pytest

pytest.importorskip("pytesseract")
pymupdf = pytest.importorskip("pymupdf")

if shutil.which("tesseract") is None:
    pytest.skip("system tesseract not installed", allow_module_level=True)

from shielded_markitdown.sanitizers.pdf_rasterize import rasterize_pdf_to_text


def test_rasterize_pdf_to_text_recovers_visible_text(tmp_path: Path) -> None:
    source = tmp_path / "page.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 100), "HELLO WORLD", fontsize=24)
    document.save(str(source))
    document.close()

    text = rasterize_pdf_to_text(source, dpi=200)

    assert "HELLO" in text.upper()
