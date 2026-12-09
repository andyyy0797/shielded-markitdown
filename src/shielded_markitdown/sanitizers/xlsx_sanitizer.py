"""XLSX sanitizer that rebuilds the OOXML package without risky parts."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any

from shielded_markitdown.exceptions import MissingOptionalDependencyError
from shielded_markitdown.models import AuditEvent
from shielded_markitdown.sanitizers._ooxml import rebuild_package, strip_dropped_refs

_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

_DROPPED_ROOTS = (
    "xl/externalLinks/",
    "xl/embeddings/",
    "xl/activeX/",
    "customXml/",
)
_DROPPED_PARTS = frozenset({"xl/vbaProject.bin"})
_RISKY_REL_MARKERS = ("vbaProject", "oleObject")


def _should_drop_part(name: str) -> bool:
    return name in _DROPPED_PARTS or name.startswith(_DROPPED_ROOTS)


def _sanitize_workbook(
    data: bytes,
    et: ModuleType,
    stdlib_et: ModuleType,
    dropped_ids: set[str],
) -> tuple[bytes, dict[str, int]]:
    root = et.fromstring(data)
    parent_map = {child: parent for parent in root.iter() for child in parent}

    removed_references = 0
    for element in list(root.iter(f"{{{_S_NS}}}externalReferences")):
        parent: Any = parent_map.get(element)
        if parent is not None:
            parent.remove(element)
            removed_references += 1

    stripped = strip_dropped_refs(root, dropped_ids)
    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized, {
        "removed_external_references": removed_references,
        "stripped_refs": stripped,
    }


def _strip_worksheet_refs(
    data: bytes,
    et: ModuleType,
    stdlib_et: ModuleType,
    dropped_ids: set[str],
) -> tuple[bytes, dict[str, int]]:
    root = et.fromstring(data)
    stripped = strip_dropped_refs(root, dropped_ids)
    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized, {"stripped_refs": stripped}


class XlsxSanitizer:
    def sanitize(self, source: Path, destination: Path) -> list[AuditEvent]:
        try:
            from defusedxml import ElementTree as et
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[xlsx]' extra to sanitize XLSX files."
            ) from error

        import xml.etree.ElementTree as stdlib_et

        def transform(
            name: str, data: bytes, dropped_ids: set[str]
        ) -> tuple[bytes, dict[str, int]]:
            if name == "xl/workbook.xml":
                return _sanitize_workbook(data, et, stdlib_et, dropped_ids)
            if name.startswith(("xl/worksheets/", "xl/drawings/")) and name.endswith(
                ".xml"
            ):
                return _strip_worksheet_refs(data, et, stdlib_et, dropped_ids)
            return data, {}

        counters = rebuild_package(
            source,
            destination,
            et,
            stdlib_et,
            should_drop=_should_drop_part,
            risky_markers=_RISKY_REL_MARKERS,
            transform=transform,
        )

        return [
            AuditEvent(
                stage="sanitize",
                action="xlsx_sanitized",
                detail=(
                    f"Sanitized XLSX: dropped {counters.get('dropped_parts', 0)} risky part(s), "
                    f"removed {counters.get('removed_relationships', 0)} relationship(s), "
                    f"removed {counters.get('removed_external_references', 0)} external reference block(s), "
                    f"stripped {counters.get('stripped_refs', 0)} external ref(s)."
                ),
            )
        ]
