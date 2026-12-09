"""PDF sanitizer that scrubs hidden text, scripts, links and metadata.

In addition to structural scrubbing, text that is effectively invisible is
removed by redaction. Instead of assuming a white background, each page is
rendered and the contrast between a text span's colour and the *actual*
background around it is measured. This removes white-on-white text without
damaging visible white text on a dark background.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from shielded_markitdown.exceptions import MissingOptionalDependencyError
from shielded_markitdown.models import AuditEvent

_Color = tuple[float, float, float]
_MIN_BBOX_PIXELS = 64


def _is_invisible_by_props(span: dict[str, Any]) -> bool:
    if float(span.get("opacity", 1)) <= 0:
        return True
    return int(span.get("type", 0)) == 3


def _relative_luminance(color: _Color) -> float:
    def channel(value: float) -> float:
        value = min(max(value, 0.0), 1.0)
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(component) for component in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(first: _Color, second: _Color) -> float:
    first_luminance = _relative_luminance(first)
    second_luminance = _relative_luminance(second)
    lighter, darker = (
        (first_luminance, second_luminance)
        if first_luminance >= second_luminance
        else (second_luminance, first_luminance)
    )
    return (lighter + 0.05) / (darker + 0.05)


def _pixel_regions(
    page: Any, pix: Any, bbox: Sequence[float], pad: int
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
    scale_x = pix.width / page.rect.width
    scale_y = pix.height / page.rect.height
    x0, y0, x1, y1 = bbox
    outer = (
        max(0, int(x0 * scale_x) - pad),
        max(0, int(y0 * scale_y) - pad),
        min(pix.width, int(x1 * scale_x) + pad + 1),
        min(pix.height, int(y1 * scale_y) + pad + 1),
    )
    inner = (
        max(0, int(x0 * scale_x)),
        max(0, int(y0 * scale_y)),
        min(pix.width, int(x1 * scale_x) + 1),
        min(pix.height, int(y1 * scale_y) + 1),
    )
    if outer[2] <= outer[0] or outer[3] <= outer[1]:
        return None
    return outer, inner


def _sample_mode(
    pix: Any,
    region: tuple[int, int, int, int],
    exclude: tuple[int, int, int, int] | None = None,
) -> _Color | None:
    x0, y0, x1, y1 = region
    step = 1
    if (x1 - x0) * (y1 - y0) > 40000:
        step = 2

    samples = pix.samples
    stride = pix.stride
    channels = pix.n
    counts: dict[tuple[int, int, int], list[int]] = {}

    for y in range(y0, y1, step):
        if exclude is not None and exclude[1] <= y < exclude[3]:
            row_inside = True
        else:
            row_inside = False
        row_offset = y * stride
        for x in range(x0, x1, step):
            if row_inside and exclude is not None and exclude[0] <= x < exclude[2]:
                continue
            offset = row_offset + x * channels
            red = samples[offset]
            green = samples[offset + 1]
            blue = samples[offset + 2]
            key = (red >> 4, green >> 4, blue >> 4)
            entry = counts.get(key)
            if entry is None:
                counts[key] = [1, red, green, blue]
            else:
                entry[0] += 1
                entry[1] += red
                entry[2] += green
                entry[3] += blue

    if not counts:
        return None
    count, red_sum, green_sum, blue_sum = max(counts.values(), key=lambda e: e[0])
    return (
        red_sum / count / 255.0,
        green_sum / count / 255.0,
        blue_sum / count / 255.0,
    )


def _background_color(
    pix: Any, outer: tuple[int, int, int, int], inner: tuple[int, int, int, int]
) -> _Color | None:
    ring = _sample_mode(pix, outer, exclude=inner)
    if ring is not None:
        return ring
    return _sample_mode(pix, outer)


def _ink_pixels(
    pix: Any,
    region: tuple[int, int, int, int],
    background: _Color,
    tolerance: int,
) -> int:
    """Count pixels that differ from the background (i.e. visible "ink").

    Comparing against the background instead of the declared text colour keeps
    thin, anti-aliased glyphs (e.g. underscores) that never reach the exact
    colour, while still reporting zero for a uniformly covered region.
    """
    x0, y0, x1, y1 = region
    target = (
        background[0] * 255.0,
        background[1] * 255.0,
        background[2] * 255.0,
    )
    samples = pix.samples
    stride = pix.stride
    channels = pix.n

    step = 1
    if (x1 - x0) * (y1 - y0) > 40000:
        step = 2

    count = 0
    for y in range(y0, y1, step):
        row_offset = y * stride
        for x in range(x0, x1, step):
            offset = row_offset + x * channels
            if (
                abs(samples[offset] - target[0]) > tolerance
                or abs(samples[offset + 1] - target[1]) > tolerance
                or abs(samples[offset + 2] - target[2]) > tolerance
            ):
                count += 1
    return count


def _is_hidden_span(
    page: Any,
    pix: Any,
    span: dict[str, Any],
    min_contrast: float,
    min_ink_pixels: int,
    ink_tolerance: int,
) -> bool:
    if _is_invisible_by_props(span):
        return True

    color = span.get("color")
    if not (isinstance(color, (tuple, list)) and len(color) >= 3):
        return False

    regions = _pixel_regions(page, pix, span["bbox"], pad=3)
    if regions is None:
        return False
    outer, inner = regions

    text_color: _Color = (float(color[0]), float(color[1]), float(color[2]))

    # Low contrast: the text colour is too close to the background around it.
    background = _background_color(pix, outer, inner)
    if background is not None and _contrast_ratio(text_color, background) < min_contrast:
        return True

    # Occlusion: the span region is flat background because the text is covered
    # by an opaque shape or image. Only apply this to spans with real text —
    # punctuation and underscores can render outside their reported bbox.
    text = "".join(chr(char[0]) for char in span.get("chars", [])).strip()
    if not any(character.isalnum() for character in text):
        return False
    inner_area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    if inner_area < _MIN_BBOX_PIXELS or background is None:
        return False
    return _ink_pixels(pix, inner, background, ink_tolerance) < min_ink_pixels


def _redact_hidden_spans(
    document: Any,
    pymupdf: Any,
    visibility_dpi: int,
    min_contrast: float,
    min_ink_pixels: int,
    ink_tolerance: int,
) -> int:
    redacted = 0
    for page in document:
        pix = page.get_pixmap(dpi=visibility_dpi, alpha=False)
        rotation = int(getattr(page, "rotation", 0) or 0)
        rects: list[Any] = []
        for span in page.get_texttrace():
            if _is_invisible_by_props(span):
                should_redact = True
            elif rotation:
                # Rotated pages: coordinate mapping is unreliable, so keep
                # colour-based decisions conservative (fail-open).
                should_redact = False
            else:
                should_redact = _is_hidden_span(
                    page, pix, span, min_contrast, min_ink_pixels, ink_tolerance
                )
            if not should_redact:
                continue
            rect = pymupdf.Rect(span["bbox"])
            if not rect.is_empty:
                rects.append(rect)
        if not rects:
            continue
        for rect in rects:
            page.add_redact_annot(rect)
        page.apply_redactions()
        redacted += len(rects)
    return redacted


class PdfSanitizer:
    def __init__(
        self,
        *,
        visibility_dpi: int = 150,
        min_contrast: float = 1.5,
        min_ink_pixels: int = 2,
        ink_tolerance: int = 40,
    ) -> None:
        self._visibility_dpi = visibility_dpi
        self._min_contrast = min_contrast
        self._min_ink_pixels = min_ink_pixels
        self._ink_tolerance = ink_tolerance

    def sanitize(self, source: Path, destination: Path) -> list[AuditEvent]:
        try:
            import pymupdf
        except ImportError as error:
            raise MissingOptionalDependencyError(
                "Install the 'shielded-markitdown[pdf]' extra to sanitize PDFs."
            ) from error

        document: Any = pymupdf.open(str(source))  # type: ignore[no-untyped-call]
        try:
            pages = document.page_count
            document.scrub(
                attached_files=True,
                clean_pages=True,
                embedded_files=True,
                hidden_text=True,
                javascript=True,
                metadata=True,
                xml_metadata=True,
                remove_links=True,
                redactions=True,
                reset_fields=True,
                reset_responses=True,
                thumbnails=True,
            )
            hidden_spans = _redact_hidden_spans(
                document,
                pymupdf,
                self._visibility_dpi,
                self._min_contrast,
                self._min_ink_pixels,
                self._ink_tolerance,
            )
            document.set_toc([])
            document.save(str(destination), garbage=4, deflate=True, clean=True)
        finally:
            document.close()

        return [
            AuditEvent(
                stage="sanitize",
                action="pdf_scrubbed",
                detail=(
                    f"Scrubbed PDF: {pages} page(s); removed {hidden_spans} "
                    "invisible/low-contrast span(s), JavaScript, links, metadata "
                    "and attachments."
                ),
            )
        ]
