"""PPTX sanitizer that rebuilds the OOXML package without risky parts."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any

from shielded_markitdown.exceptions import MissingOptionalDependencyError
from shielded_markitdown.models import AuditEvent
from shielded_markitdown.sanitizers._ooxml import (
    R_ATTRS,
    rebuild_package,
    strip_dropped_refs,
)

_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

_DROPPED_ROOTS = (
    "ppt/embeddings/",
    "ppt/activeX/",
    "customXml/",
    "docMetadata/",
    "ppt/comments/",
)
_DROPPED_PARTS = frozenset({"ppt/vbaProject.bin", "ppt/authors.xml"})
_RISKY_REL_MARKERS = ("vbaProject", "oleObject", "attachedTemplate")

_LINKED_PREFIXES = (
    "ppt/slides/",
    "ppt/slideLayouts/",
    "ppt/slideMasters/",
    "ppt/notesSlides/",
)


def _should_drop_part(name: str) -> bool:
    return name in _DROPPED_PARTS or name.startswith(_DROPPED_ROOTS)


def _sanitize_linked_part(
    data: bytes,
    et: ModuleType,
    stdlib_et: ModuleType,
    dropped_ids: set[str],
) -> tuple[bytes, dict[str, int]]:
    root = et.fromstring(data)
    stripped = strip_dropped_refs(root, dropped_ids)

    parent_map = {child: parent for parent in root.iter() for child in parent}
    removed_links = 0
    for tag in ("hlinkClick", "hlinkHover"):
        for element in list(root.iter(f"{{{_A_NS}}}{tag}")):
            if any(element.get(attribute) for attribute in R_ATTRS):
                continue
            parent: Any = parent_map.get(element)
            if parent is not None:
                parent.remove(element)
                removed_links += 1

    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized, {"stripped_refs": stripped, "removed_links": removed_links}


class PptxSanitizer:
    def sanitize(self, source: Path, destination: Path) -> list[AuditEvent]:
        try:
            from defusedxml import ElementTree as et
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[pptx]' extra to sanitize PPTX files."
            ) from error

        import xml.etree.ElementTree as stdlib_et

        def transform(
            name: str, data: bytes, dropped_ids: set[str]
        ) -> tuple[bytes, dict[str, int]]:
            is_slide = name.endswith(".xml") and name.startswith(_LINKED_PREFIXES)
            if name == "ppt/presentation.xml" or is_slide:
                return _sanitize_linked_part(data, et, stdlib_et, dropped_ids)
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
                action="pptx_sanitized",
                detail=(
                    f"Sanitized PPTX: dropped {counters.get('dropped_parts', 0)} risky part(s), "
                    f"removed {counters.get('removed_relationships', 0)} relationship(s), "
                    f"stripped {counters.get('stripped_refs', 0)} external ref(s), "
                    f"removed {counters.get('removed_links', 0)} hyperlink action(s)."
                ),
            )
        ]
