from __future__ import annotations

import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from shielded_markitdown.chunking import (
    chunk_by_tokens,
    iter_sentences,
    iter_spans,
    merge_ranges,
)
from shielded_markitdown.config import SanitizeConfig
from shielded_markitdown.exceptions import UnsafeContentError
from shielded_markitdown.models import AuditEvent, ConversionResult
from shielded_markitdown.normalizer import normalize_markdown
from shielded_markitdown.prompt_guard import (
    DEFAULT_MODEL_ID,
    PromptScanner,
    create_scanner,
)
from shielded_markitdown.sanitizers import DocumentSanitizer, default_sanitizer_registry
from shielded_markitdown.sanitizers.pdf_rasterize import rasterize_pdf_to_text


class _MarkItDownConverter(Protocol):
    def convert(self, source: str | Path) -> object: ...


class SafeMarkItDown:
    def __init__(
        self,
        config: SanitizeConfig | None = None,
        *,
        converter: _MarkItDownConverter | None = None,
        scanner: PromptScanner | None = None,
        sanitizers: Mapping[str, DocumentSanitizer] | None = None,
    ) -> None:
        self.config = config or SanitizeConfig()
        self._converter = converter
        self._scanner = scanner
        self._auto_scanner: PromptScanner | None = None
        self._sanitizers: dict[str, DocumentSanitizer] = (
            dict(sanitizers)
            if sanitizers is not None
            else default_sanitizer_registry(self.config)
        )

    def convert(self, source: str | Path) -> ConversionResult:
        path = Path(source)
        events: list[AuditEvent] = []

        rasterize = path.suffix.lower() == ".pdf" and self.config.pdf_rasterize

        with tempfile.TemporaryDirectory(prefix="shielded-markitdown-") as tmp:
            conversion_source = self._prepare_source(path, Path(tmp), events)
            if rasterize:
                markdown = rasterize_pdf_to_text(conversion_source, self.config.pdf_dpi)
                events.append(
                    AuditEvent(
                        stage="sanitize",
                        action="pdf_rasterized",
                        detail=(
                            "Rendered PDF pages to images and OCR'd the visible text "
                            f"at {self.config.pdf_dpi} dpi."
                        ),
                    )
                )
            else:
                markdown = self._convert_to_markdown(conversion_source)

        normalized = normalize_markdown(markdown)
        if normalized != markdown:
            events.append(
                AuditEvent(
                    stage="normalization",
                    action="normalized",
                    detail=(
                        "Applied Unicode NFKC normalization and removed selected "
                        "invisible characters."
                    ),
                )
            )

        scanner = self._resolve_scanner()
        if scanner is None:
            events.append(
                AuditEvent(
                    stage="scan",
                    action="skipped",
                    detail="Prompt scanner not enabled; set enable_scan=True to enable scanning.",
                )
            )
            return ConversionResult(
                clean_markdown=normalized,
                audit_events=events,
                risk_score=None,
                redacted=False,
            )

        clean_markdown, scan_events, risk_score, redacted = self._scan(normalized, scanner)
        events.extend(scan_events)
        return ConversionResult(
            clean_markdown=clean_markdown,
            audit_events=events,
            risk_score=risk_score,
            redacted=redacted,
        )

    def _prepare_source(self, path: Path, tmp_dir: Path, events: list[AuditEvent]) -> Path:
        if not self.config.sanitize:
            events.append(
                AuditEvent(
                    stage="sanitize",
                    action="skipped",
                    detail="Sanitization disabled by config.",
                )
            )
            return path

        suffix = path.suffix.lower()
        sanitizer = self._sanitizers.get(suffix)
        if sanitizer is None:
            events.append(
                AuditEvent(
                    stage="sanitize",
                    action="skipped",
                    detail=f"No sanitizer registered for '{suffix}'.",
                )
            )
            return path

        destination = tmp_dir / f"sanitized{suffix}"
        events.extend(sanitizer.sanitize(path, destination))
        return destination

    def _convert_to_markdown(self, source: Path) -> str:
        converter = self._converter or self._create_converter()
        result = converter.convert(source)
        markdown = getattr(result, "markdown", None)
        if not isinstance(markdown, str):
            raise TypeError(
                "MarkItDown converter result must have a string 'markdown' attribute"
            )
        return markdown

    def _resolve_scanner(self) -> PromptScanner | None:
        if self._scanner is not None:
            return self._scanner
        if not self.config.enable_scan:
            return None
        if self._auto_scanner is None:
            self._auto_scanner = create_scanner(
                model_id=self.config.scanner_model or DEFAULT_MODEL_ID,
                local_files_only=self.config.scanner_local_files_only,
            )
        return self._auto_scanner

    @staticmethod
    def _score_texts(scanner: PromptScanner, texts: list[str]) -> list[float]:
        score_batch = getattr(scanner, "score_batch", None)
        if callable(score_batch):
            batched: list[float] = list(score_batch(texts))
            return batched
        return [scanner.score(text) for text in texts]

    def _redaction_ranges(
        self,
        text: str,
        scanner: PromptScanner,
        dangerous: list[tuple[int, int, float]],
    ) -> list[tuple[int, int]]:
        """Refine flagged chunks to sentence granularity, with a fail-safe.

        Each flagged chunk is split into sentences and re-scored; only flagged
        sentences are redacted. If no sentence individually exceeds the threshold
        (e.g. an attack spread across sentences), the whole chunk is redacted.
        """
        if not self.config.sentence_redaction:
            return [(start, end) for start, end, _score in dangerous]

        ranges: list[tuple[int, int]] = []
        for start, end, _score in dangerous:
            sentences = [
                (start + sentence_start, start + sentence_end)
                for sentence_start, sentence_end in iter_sentences(text[start:end])
                if sentence_end > sentence_start
            ]
            if len(sentences) <= 1:
                ranges.append((start, end))
                continue
            sentence_scores = self._score_texts(
                scanner, [text[s:e] for s, e in sentences]
            )
            flagged = [
                (s, e)
                for (s, e), score in zip(sentences, sentence_scores)
                if score >= self.config.risk_threshold
            ]
            ranges.extend(flagged if flagged else [(start, end)])
        return ranges

    def _chunk(self, text: str, scanner: PromptScanner) -> list[tuple[int, int, str]]:
        count_tokens = getattr(scanner, "count_tokens", None)
        if self.config.token_aware and callable(count_tokens):
            return list(chunk_by_tokens(text, count_tokens, self.config.max_tokens))
        return list(iter_spans(text, self.config.chunk_size, self.config.chunk_overlap))

    def _scan(
        self, text: str, scanner: PromptScanner
    ) -> tuple[str, list[AuditEvent], float, bool]:
        spans = self._chunk(text, scanner)
        chunks = [chunk for _start, _end, chunk in spans]
        scores = self._score_texts(scanner, chunks)

        dangerous: list[tuple[int, int, float]] = []
        risk_score = 0.0
        for (start, end, _chunk), score in zip(spans, scores):
            risk_score = max(risk_score, score)
            if score >= self.config.risk_threshold:
                dangerous.append((start, end, score))

        if not dangerous:
            return (
                text,
                [
                    AuditEvent(
                        stage="scan",
                        action="scanned",
                        detail=f"Scanned {len(spans)} chunk(s); none flagged.",
                    )
                ],
                risk_score,
                False,
            )

        detail = (
            f"{len(dangerous)} chunk(s) scored >= risk_threshold "
            f"({self.config.risk_threshold})."
        )
        if self.config.on_injection == "raise":
            raise UnsafeContentError(
                f"Unsafe content detected: {detail}",
                score=risk_score,
                events=[AuditEvent(stage="scan", action="flagged", detail=detail)],
            )

        merged = merge_ranges(self._redaction_ranges(text, scanner, dangerous))
        pieces: list[str] = []
        cursor = 0
        for start, end in merged:
            pieces.append(text[cursor:start])
            pieces.append(self.config.redaction_marker)
            cursor = end
        pieces.append(text[cursor:])
        return (
            "".join(pieces),
            [
                AuditEvent(
                    stage="scan",
                    action="redacted",
                    detail=f"Redacted {len(merged)} region(s).",
                )
            ],
            risk_score,
            True,
        )

    @staticmethod
    def _create_converter() -> _MarkItDownConverter:
        try:
            from markitdown import MarkItDown
        except ImportError as error:
            from shielded_markitdown.exceptions import MissingOptionalDependencyError

            raise MissingOptionalDependencyError(
                "Install the 'markitdown' package to convert documents."
            ) from error
        return MarkItDown(enable_plugins=False)
