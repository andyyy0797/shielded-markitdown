"""Shared helpers for rebuilding OOXML (ZIP + XML) packages safely."""

from __future__ import annotations

import posixpath
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

R_ATTRS = (f"{{{R_NS}}}embed", f"{{{R_NS}}}link", f"{{{R_NS}}}id")
_REL_TAG = f"{{{PKG_REL_NS}}}Relationship"
_OVERRIDE_TAG = f"{{{CT_NS}}}Override"
_EXTERNAL_PREFIXES = ("http://", "https://", "ftp://", "mailto:")

_NAMESPACES = (
    ("w", "http://schemas.openxmlformats.org/wordprocessingml/2006/main"),
    ("r", R_NS),
    ("a", "http://schemas.openxmlformats.org/drawingml/2006/main"),
    ("p", "http://schemas.openxmlformats.org/presentationml/2006/main"),
    ("s", "http://schemas.openxmlformats.org/spreadsheetml/2006/main"),
    ("wp", "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"),
    ("wp14", "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing"),
    ("pic", "http://schemas.openxmlformats.org/drawingml/2006/picture"),
    ("m", "http://schemas.openxmlformats.org/officeDocument/2006/math"),
    ("mc", "http://schemas.openxmlformats.org/markup-compatibility/2006"),
    ("w10", "urn:schemas-microsoft-com:office:word"),
    ("w14", "http://schemas.microsoft.com/office/word/2010/wordml"),
    ("w15", "http://schemas.microsoft.com/office/word/2012/wordml"),
    ("v", "urn:schemas-microsoft-com:vml"),
    ("o", "urn:schemas-microsoft-com:office:office"),
)

PartTransform = Callable[[str, bytes, set[str]], tuple[bytes, dict[str, int]]]


def register_namespaces(stdlib_et: ModuleType) -> None:
    for prefix, uri in _NAMESPACES:
        stdlib_et.register_namespace(prefix, uri)


def is_external_target(target: str, target_mode: str) -> bool:
    if target_mode == "External":
        return True
    lowered = target.strip().lower()
    return (
        lowered.startswith(_EXTERNAL_PREFIXES)
        or lowered.startswith("//")
        or "://" in lowered
    )


def _owner_dir(rels_name: str) -> str:
    directory, _, _filename = rels_name.rpartition("/")
    if directory.endswith("_rels"):
        return directory[: -len("/_rels")] if directory != "_rels" else ""
    return directory


def _resolve_target(owner_dir: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    if "://" in target:
        return target
    joined = posixpath.join(owner_dir, target) if owner_dir else target
    return posixpath.normpath(joined)


def sanitize_rels(
    data: bytes,
    et: ModuleType,
    stdlib_et: ModuleType,
    risky_markers: tuple[str, ...],
    *,
    owner_dir: str = "",
    dropped_names: frozenset[str] = frozenset(),
) -> tuple[bytes, set[str]]:
    root = et.fromstring(data)
    dropped: set[str] = set()
    removed = False
    for relationship in list(root):
        if relationship.tag != _REL_TAG:
            continue
        rel_type = relationship.get("Type", "")
        target = relationship.get("Target", "")
        target_mode = relationship.get("TargetMode", "")
        target_dropped = _resolve_target(owner_dir, target) in dropped_names
        if (
            is_external_target(target, target_mode)
            or target_dropped
            or any(marker in rel_type for marker in risky_markers)
        ):
            rel_id = relationship.get("Id")
            if rel_id:
                dropped.add(rel_id)
            root.remove(relationship)
            removed = True

    if not removed:
        return data, dropped
    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized, dropped


def sanitize_content_types(
    data: bytes, et: ModuleType, stdlib_et: ModuleType, dropped_names: set[str]
) -> bytes:
    root = et.fromstring(data)
    removed = False
    for override in list(root):
        if override.tag != _OVERRIDE_TAG:
            continue
        part_name = (override.get("PartName") or "").lstrip("/")
        if part_name in dropped_names:
            root.remove(override)
            removed = True
    if not removed:
        return data
    serialized: bytes = stdlib_et.tostring(root, encoding="utf-8", xml_declaration=True)
    return serialized


def rels_for_part(name: str) -> str:
    directory, _, filename = name.rpartition("/")
    if directory:
        return f"{directory}/_rels/{filename}.rels"
    return f"_rels/{filename}.rels"


def strip_dropped_refs(root: Any, dropped_ids: set[str]) -> int:
    changed = 0
    for element in root.iter():
        for attribute in R_ATTRS:
            if element.get(attribute) in dropped_ids:
                del element.attrib[attribute]
                changed += 1
    return changed


def rebuild_package(
    source: Path,
    destination: Path,
    et: ModuleType,
    stdlib_et: ModuleType,
    *,
    should_drop: Callable[[str], bool],
    risky_markers: tuple[str, ...],
    transform: PartTransform,
) -> dict[str, int]:
    register_namespaces(stdlib_et)
    counters: dict[str, int] = {"dropped_parts": 0, "removed_relationships": 0}

    with zipfile.ZipFile(source) as source_zip:
        names = source_zip.namelist()
        dropped_names = {name for name in names if should_drop(name)}

        rels_data: dict[str, bytes] = {}
        rel_ids: dict[str, set[str]] = {}
        frozen_dropped = frozenset(dropped_names)
        for name in names:
            if name.endswith(".rels"):
                data, ids = sanitize_rels(
                    source_zip.read(name),
                    et,
                    stdlib_et,
                    risky_markers,
                    owner_dir=_owner_dir(name),
                    dropped_names=frozen_dropped,
                )
                rels_data[name] = data
                rel_ids[name] = ids

        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as target_zip:
            for item in source_zip.infolist():
                name = item.filename
                if name.endswith("/"):
                    continue
                if should_drop(name):
                    counters["dropped_parts"] += 1
                    continue
                if name in rels_data:
                    counters["removed_relationships"] += len(rel_ids[name])
                    data = rels_data[name]
                elif name == "[Content_Types].xml":
                    data = sanitize_content_types(
                        source_zip.read(name), et, stdlib_et, dropped_names
                    )
                else:
                    data, part_counters = transform(
                        name,
                        source_zip.read(name),
                        rel_ids.get(rels_for_part(name), set()),
                    )
                    for key, value in part_counters.items():
                        counters[key] = counters.get(key, 0) + value
                target_zip.writestr(item, data)

    return counters
