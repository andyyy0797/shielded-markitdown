import zipfile
from pathlib import Path

import pytest

from shielded_markitdown.sanitizers import DocxSanitizer

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

_DOCUMENT_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}">
  <w:body>
    <w:p>
      <w:r><w:t>Visible</w:t></w:r>
      <w:r><w:rPr><w:vanish/></w:rPr><w:t>HiddenSecret</w:t></w:r>
      <w:hyperlink r:id="rId9"><w:r><w:t>linktext</w:t></w:r></w:hyperlink>
    </w:p>
  </w:body>
</w:document>"""

_DOCUMENT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://evil.example/x" TargetMode="External"/>
</Relationships>"""

_ROOT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

_CONTENT_TYPES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{CT_NS}">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
</Types>"""

_STYLES_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{W_NS}"/>"""

_COMMENTS_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments xmlns:w="{W_NS}"/>"""


def _build_docx(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("word/document.xml", _DOCUMENT_XML)
        archive.writestr("word/_rels/document.xml.rels", _DOCUMENT_RELS)
        archive.writestr("word/styles.xml", _STYLES_XML)
        archive.writestr("word/comments.xml", _COMMENTS_XML)
        archive.writestr("word/vbaProject.bin", b"macro-bytes")


def test_docx_sanitizer_strips_risky_content(tmp_path: Path) -> None:
    source = tmp_path / "in.docx"
    destination = tmp_path / "out.docx"
    _build_docx(source)

    events = DocxSanitizer().sanitize(source, destination)

    assert [event.action for event in events] == ["docx_sanitized"]
    with zipfile.ZipFile(destination) as archive:
        names = set(archive.namelist())
        assert "word/vbaProject.bin" not in names
        assert "word/comments.xml" not in names

        document_rels = archive.read("word/_rels/document.xml.rels").decode()
        assert "evil.example" not in document_rels
        assert "rId1" in document_rels

        document = archive.read("word/document.xml").decode()
        assert "Visible" in document
        assert "HiddenSecret" not in document
        assert "linktext" in document
        assert "hyperlink" not in document
        assert "evil.example" not in document

        content_types = archive.read("[Content_Types].xml").decode()
        assert "comments.xml" not in content_types


def test_docx_sanitized_output_still_converts(tmp_path: Path) -> None:
    pytest.importorskip("mammoth")
    from markitdown import MarkItDown

    source = tmp_path / "in.docx"
    destination = tmp_path / "out.docx"
    _build_docx(source)
    DocxSanitizer().sanitize(source, destination)

    markdown = MarkItDown(enable_plugins=False).convert(destination).markdown
    assert "Visible" in markdown
