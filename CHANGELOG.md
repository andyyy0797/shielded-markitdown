# Changelog

All notable changes to this project are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-12-09

### Added

- GitHub Actions CI (lint, type-check, tests on Python 3.11–3.13, build check).
- Release workflow publishing to PyPI via Trusted Publishing with attestations,
  plus TestPyPI dry-run support.
- Dependabot configuration for Python dependencies and GitHub Actions.
- Documentation site built with [Zensical](https://zensical.org/) (`zensical.toml`)
  with threat model, design and generated API reference, deployed to GitHub Pages.
- Token-aware chunking (`chunk_by_tokens`, `max_tokens`, `token_aware`); scanners
  expose `count_tokens()` so chunks fit the model context window.
- PPTX and XLSX sanitizers (`[pptx]`, `[xlsx]` extras): drop macros, embedded
  objects, external links and cross-workbook references.
- CLI: `--json`, stdin (`-`), `--version`, config flags (`--enable-scan`,
  `--on-injection`, `--risk-threshold`, `--chunk-size`, `--max-tokens`, …) and
  distinct exit codes (`0` success, `1` error, `2` unsafe content).
- Default scanner is **Llama Prompt Guard 2 86M**, loaded from an ungated
  community mirror (`project-free-llama/Llama-Prompt-Guard-2-86M`);
  `scanner_model` / `--scanner-model` selects the 22M or legacy model, with a
  tolerant label→index fallback for mirrors that omit `id2label`.
- Optional PDF rasterize + OCR (`pdf_rasterize`, `pdf_dpi`, `[ocr]` extra) for
  visual-equivalence sanitization of image-only hidden text.
- `shielded-markitdown-export-onnx` command to export a Prompt Guard model to
  ONNX for `OnnxPromptScanner`.

### Changed

- OOXML sanitization (DOCX/PPTX/XLSX) shares a common `_ooxml` rebuild helper;
  relationships pointing at dropped parts are now removed too.
- Scanner performance: `create_scanner` caches scanners per process,
  `SafeMarkItDown` reuses one auto-loaded scanner across conversions, and chunks
  are scored with batched `score_batch()` calls.
- `scanner_local_files_only` / `--scanner-local-files-only` loads models from the
  local cache without network checks.
- Sentence-level redaction: flagged chunks are refined to individual sentences,
  with a fail-safe whole-chunk redaction when no sentence exceeds the threshold.
- `scripts/smoke_pg2.py` for repeatable real-model validation (manual, not in CI).
- `main()` accepts an optional `argv` for testability.

## [0.1.0]

### Added

- `SafeMarkItDown` conversion pipeline: format sanitization → MarkItDown
  conversion → Unicode normalization → optional prompt-injection scanning.
- PDF sanitization via PyMuPDF `Document.scrub()` (hidden text, JavaScript,
  links, attachments, embedded files, metadata).
- PDF sanitizer removes effectively-invisible text: low contrast against the
  rendered background, occlusion by opaque shapes/images, transparent and
  render-mode-invisible spans. Catches white-on-white and covered injections
  without removing white text on dark backgrounds (`pdf_visibility_dpi`,
  `pdf_min_contrast`, `pdf_min_ink_pixels`, `pdf_ink_tolerance`).
- DOCX sanitization that rebuilds the OOXML package without macros, embedded
  objects, custom XML, comments, tracked changes, hidden runs and external
  relationships.
- Chunk-level prompt inspection with Meta Prompt Guard (`TransformersPromptScanner`
  and an experimental `OnnxPromptScanner`), configurable `raise` / `redact`
  behavior.
- Structured `AuditEvent` trail and `risk_score` / `redacted` on `ConversionResult`.
- `split_text` / `iter_spans` / `merge_ranges` chunking utilities.
