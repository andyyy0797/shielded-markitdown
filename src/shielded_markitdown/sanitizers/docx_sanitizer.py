"""DOCX sanitizer that rebuilds the OOXML package without risky parts."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any

from shielded_markitdown.exceptions import MissingOptionalDependencyError
from shielded_markitdown.models import AuditEvent
from shielded_markitdown.sanitizers._ooxml import (
    R_NS,
    rebuild_package,
    strip_dropped_refs,
)

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W = f"{{{_W_NS}}}"
_R = f"{{{R_NS}}}"

_DROPPED_ROOTS = ("word/embeddings/", "word/activeX/", "customXml/")
_DROPPED_PARTS = frozenset(
    {
        "word/vbaProject.bin",
        "word/vbaData.xml",
        "word/comments.xml",
        "word/commentsExtended.xml",
        "word/commentsIds.xml",
        "word/people.xml",
        "word/glossary/document.xml",
    }
)
_RISKY_REL_MARKERS = ("vbaProject", "oleObject", "attachedTemplate")


def _should_drop_part(name: str) -> bool:
    return name in _DROPPED_PARTS or name.startswith(_DROPPED_ROOTS)


def _sanitize_document(
    data: bytes,
    et: ModuleType,
    stdlib_et: ModuleType,
    dropped_rel_ids: set[str],
) -> tuple[bytes, dict[str, int]]:
    root = et.fromstring(data)
    parent_map = {child: parent for parent in root.iter() for child in parent}

    def drop(element: Any) -> None:
        parent = parent_map.get(element)
        if parent is not None:
            parent.remove(element)

    for tag in ("del", "ins", "altChunk"):
        for element in list(root.iter(_W + tag)):
            drop(element)

    for tag in ("commentReference", "commentRangeStart", "commentRangeEnd"):
        for element in list(root.iter(_W + tag)):
            drop(element)

    hidden_runs = 0
    for run in list(root.iter(_W + "r")):
        for vanish in run.iter(_W + "vanish"):
            value = vanish.get(_W + "val")
            if value in (None, "true", "1", "on"):
                drop(run)
                hidden_runs += 1
                break

    unwrapped = 0
    for hyperlink in list(root.iter(_W + "hyperlink")):
        if hyperlink.get(_R + "id") not in dropped_rel_ids:
            continue
        parent = parent_map.get(hyperlink)
        if parent is None:
            continue
        index = list(parent).index(hyperlink)
        children = list(hyperlink)
        parent.remove(hyperlink)
        for offset, child in enumerate(children):
            parent.insert(index + offset, child)
        unwrapped += 1

    stripped = strip_dropped_refs(root, dropped_rel_ids)
    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized, {
        "hidden_runs": hidden_runs,
        "unwrapped_hyperlinks": unwrapped,
        "stripped_refs": stripped,
    }


class DocxSanitizer:
    def sanitize(self, source: Path, destination: Path) -> list[AuditEvent]:
        try:
            from defusedxml import ElementTree as et
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[docx]' extra to sanitize DOCX files."
            ) from error

        import xml.etree.ElementTree as stdlib_et

        def transform(
            name: str, data: bytes, dropped_ids: set[str]
        ) -> tuple[bytes, dict[str, int]]:
            if name == "word/document.xml":
                return _sanitize_document(data, et, stdlib_et, dropped_ids)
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
                action="docx_sanitized",
                detail=(
                    f"Sanitized DOCX: dropped {counters.get('dropped_parts', 0)} risky part(s), "
                    f"removed {counters.get('removed_relationships', 0)} relationship(s), "
                    f"removed {counters.get('hidden_runs', 0)} hidden/risky run(s), "
                    f"unwrapped {counters.get('unwrapped_hyperlinks', 0)} external hyperlink(s)."
                ),
            )
        ]
