import zipfile
from pathlib import Path

from shielded_markitdown.sanitizers import XlsxSanitizer

S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

_CONTENT_TYPES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="{CT_NS}">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/externalLinks/externalLink1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.externalLink+xml"/>
</Types>"""

_ROOT_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

_WORKBOOK = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="{S_NS}" xmlns:r="{R_NS}">
  <sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>
  <externalReferences><externalReference r:id="rId9"/></externalReferences>
</workbook>"""

_WORKBOOK_RELS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{PKG_REL_NS}">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/externalLink" Target="externalLinks/externalLink1.xml"/>
</Relationships>"""

_SHEET = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="{S_NS}">
  <sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Hello sheet</t></is></c></row></sheetData>
</worksheet>"""

_EXTERNAL_LINK = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<externalLink xmlns="{S_NS}"/>"""


def _build_xlsx(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("xl/workbook.xml", _WORKBOOK)
        archive.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        archive.writestr("xl/worksheets/sheet1.xml", _SHEET)
        archive.writestr("xl/externalLinks/externalLink1.xml", _EXTERNAL_LINK)
        archive.writestr("xl/vbaProject.bin", b"macro-bytes")


def test_xlsx_sanitizer_strips_risky_content(tmp_path: Path) -> None:
    source = tmp_path / "in.xlsx"
    destination = tmp_path / "out.xlsx"
    _build_xlsx(source)

    events = XlsxSanitizer().sanitize(source, destination)

    assert [event.action for event in events] == ["xlsx_sanitized"]
    with zipfile.ZipFile(destination) as archive:
        names = set(archive.namelist())
        assert "xl/vbaProject.bin" not in names
        assert not any(name.startswith("xl/externalLinks/") for name in names)

        workbook_rels = archive.read("xl/_rels/workbook.xml.rels").decode()
        assert "rId9" not in workbook_rels
        assert "rId1" in workbook_rels

        workbook = archive.read("xl/workbook.xml").decode()
        assert "externalReferences" not in workbook
        assert "Hello" not in workbook

        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
        assert "Hello sheet" in sheet

        content_types = archive.read("[Content_Types].xml").decode()
        assert "externalLink1.xml" not in content_types
