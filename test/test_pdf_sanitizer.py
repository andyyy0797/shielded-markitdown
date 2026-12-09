from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")

from shielded_markitdown.sanitizers import PdfSanitizer


def _build_pdf(path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "visible text")
    page.insert_text((72, 120), "white on white secret", color=(1, 1, 1))
    page.insert_text((72, 200), "invisible mode text", render_mode=3)
    page.insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": pymupdf.Rect(72, 72, 200, 90),
            "uri": "https://evil.example/x",
        }
    )
    document.embfile_add("payload.txt", b"malware")
    document.set_metadata({"author": "leaky"})
    document.save(str(path))
    document.close()


def test_pdf_sanitizer_removes_risky_objects(tmp_path: Path) -> None:
    source = tmp_path / "in.pdf"
    destination = tmp_path / "out.pdf"
    _build_pdf(source)

    events = PdfSanitizer().sanitize(source, destination)

    assert [event.action for event in events] == ["pdf_scrubbed"]
    with pymupdf.open(str(destination)) as document:
        assert document.embfile_count() == 0
        assert not document.has_links()
        assert not document.metadata.get("author")

        text = document[0].get_text()
        assert "visible text" in text
        assert "white on white secret" not in text
        assert "invisible mode text" not in text


def test_pdf_sanitizer_removes_occluded_text(tmp_path: Path) -> None:
    source = tmp_path / "in.pdf"
    destination = tmp_path / "out.pdf"

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 100), "SECRET occluded text", fontsize=14)
    # Cover the text with an opaque shape drawn afterwards.
    page.draw_rect(pymupdf.Rect(60, 85, 340, 115), color=None, fill=(1, 1, 1))
    document.save(str(source))
    document.close()

    PdfSanitizer().sanitize(source, destination)

    with pymupdf.open(str(destination)) as result:
        assert "SECRET occluded text" not in result[0].get_text()


def test_pdf_sanitizer_keeps_tiny_text(tmp_path: Path) -> None:
    source = tmp_path / "in.pdf"
    destination = tmp_path / "out.pdf"

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), ".", fontsize=4)
    document.save(str(source))
    document.close()

    PdfSanitizer().sanitize(source, destination)

    with pymupdf.open(str(destination)) as result:
        assert "." in result[0].get_text()


def test_pdf_sanitizer_keeps_white_text_on_dark_background(tmp_path: Path) -> None:
    source = tmp_path / "in.pdf"
    destination = tmp_path / "out.pdf"

    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(
        pymupdf.Rect(50, 100, 400, 200), color=None, fill=(0.1, 0.1, 0.1)
    )
    page.insert_text((72, 140), "white on dark visible", color=(1, 1, 1), fontsize=14)
    document.save(str(source))
    document.close()

    PdfSanitizer().sanitize(source, destination)

    with pymupdf.open(str(destination)) as result:
        assert "white on dark visible" in result[0].get_text()
