import zipfile
from pathlib import Path

from shielded_markitdown.sanitizers import PptxSanitizer

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

_CONTENT_TYPES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{CT_NS}">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>"""

_ROOT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>"""

_PRESENTATION = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="{P_NS}" xmlns:r="{R_NS}">
  <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
</p:presentation>"""

_PRESENTATION_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>"""

_SLIDE = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">
  <p:cSld><p:spTree>
    <p:sp><p:txBody><a:p><a:r><a:t>Hello slide</a:t></a:r></a:p></p:txBody></p:sp>
    <p:sp><p:spPr><a:hlinkClick r:id="rId9"/></p:spPr></p:sp>
  </p:spTree></p:cSld>
</p:sld>"""

_SLIDE_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://evil.example/x" TargetMode="External"/>
</Relationships>"""


def _build_pptx(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("ppt/presentation.xml", _PRESENTATION)
        archive.writestr("ppt/_rels/presentation.xml.rels", _PRESENTATION_RELS)
        archive.writestr("ppt/slides/slide1.xml", _SLIDE)
        archive.writestr("ppt/slides/_rels/slide1.xml.rels", _SLIDE_RELS)
        archive.writestr("ppt/vbaProject.bin", b"macro-bytes")
        archive.writestr("ppt/embeddings/oleObject1.bin", b"embedded")


def test_pptx_sanitizer_strips_risky_content(tmp_path: Path) -> None:
    source = tmp_path / "in.pptx"
    destination = tmp_path / "out.pptx"
    _build_pptx(source)

    events = PptxSanitizer().sanitize(source, destination)

    assert [event.action for event in events] == ["pptx_sanitized"]
    with zipfile.ZipFile(destination) as archive:
        names = set(archive.namelist())
        assert "ppt/vbaProject.bin" not in names
        assert "ppt/embeddings/oleObject1.bin" not in names

        slide_rels = archive.read("ppt/slides/_rels/slide1.xml.rels").decode()
        assert "evil.example" not in slide_rels

        slide = archive.read("ppt/slides/slide1.xml").decode()
        assert "Hello slide" in slide
        assert "evil.example" not in slide
        assert "hlinkClick" not in slide

        presentation_rels = archive.read("ppt/_rels/presentation.xml.rels").decode()
        assert "rId1" in presentation_rels
