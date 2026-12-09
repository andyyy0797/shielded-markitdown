# Shielded MarkItDown

A security-focused preprocessing layer for [Microsoft MarkItDown](https://github.com/microsoft/markitdown). It converts documents to Markdown and removes hidden, embedded or injected content before the result reaches an LLM agent.

[![CI](https://github.com/andyyy0797/shielded-markitdown/actions/workflows/ci.yml/badge.svg)](https://github.com/andyyy0797/shielded-markitdown/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Coverage](https://codecov.io/gh/andyyy0797/shielded-markitdown/branch/main/graph/badge.svg)](https://codecov.io/gh/andyyy0797/shielded-markitdown)
[![Docs](https://img.shields.io/badge/docs-zensical-6E56CF.svg)](https://andyyy0797.github.io/shielded-markitdown/)

<!-- Enable after the first PyPI release:
[![PyPI](https://img.shields.io/pypi/v/shielded-markitdown.svg)](https://pypi.org/project/shielded-markitdown/)
-->

## Why

Document converters turn PDFs and Office files into Markdown without distinguishing visible content from hidden content. Text can be painted white on white, drawn underneath a shape, or carry instructions aimed at the model that later reads the output.

`shielded-markitdown` runs conversion through format sanitization, Unicode normalization and optional prompt-injection scanning, and records each step as an audit event.

This is a defense-in-depth layer, not a guarantee. It reduces a class of document-borne attacks; it does not replace sandboxing or least-privilege agent design.

## How it works

```mermaid
flowchart LR
    A[Untrusted document] --> B{Format?}
    B -->|PDF| C[PyMuPDF scrub]
    B -->|DOCX| D[OOXML package rebuild]
    B -->|other| E[pass-through]
    C --> F[MarkItDown]
    D --> F
    E --> F
    F --> G[Unicode NFKC + control-char strip]
    G --> H[Chunk]
    H --> I[Prompt Guard scan]
    I -->|below threshold| J[Clean Markdown]
    I -->|flagged| K[Raise or Redact]
    K --> J
```

## Features

- Format sanitization for PDF, DOCX, PPTX and XLSX: hidden text, macros, embedded objects, external links and metadata.
- Optional PDF rasterize + OCR for visual equivalence (opt-in; needs Tesseract).
- Unicode NFKC normalization plus removal of zero-width, bidi-control and Unicode-tag characters.
- Optional prompt-injection scanning with Llama Prompt Guard 2, either raising or redacting.
- Structured audit events for every stage.
- Fail-closed sanitization: a missing sanitizer dependency raises instead of passing unsanitized output.
- Pluggable converter, sanitizers and scanner.

## Threat model

| Threat                       | Vector                                            | Defense                                        |
| ---------------------------- | ------------------------------------------------- | ---------------------------------------------- |
| Hidden text                  | invisible / white-on-white text in PDF            | `scrub()` + rendered contrast check            |
| Occluded text                | text covered by an opaque shape or image          | rendered ink-visibility check                  |
| Prompt injection             | instructions embedded in content                  | chunk scan, then raise or redact               |
| Embedded files               | PDF attachments with payloads                     | `scrub(embedded_files, attached_files)`        |
| JavaScript                   | auto-executing PDF JS                             | `scrub(javascript=True)`                       |
| External references          | OOXML images or links fetching remote URLs        | external `Relationship`s removed               |
| Macros                       | `vbaProject.bin`                                  | dropped during rebuild                         |
| Tracked changes / hidden runs | `w:ins`, `w:del`, `w:vanish`                      | stripped                                       |
| Invisible characters         | zero-width, bidi overrides, tag chars             | NFKC + control-char filter                     |
| Metadata leakage             | author, timestamps, XMP                           | `scrub(metadata, xml_metadata)`                |

## Install

```bash
pip install shielded-markitdown
# or
uv add shielded-markitdown
```

Install the optional extras you need:

```bash
pip install "shielded-markitdown[pdf,docx,pptx,xlsx]"   # sanitizers
pip install "shielded-markitdown[guard]"                # Prompt Guard (transformers + torch)
pip install "shielded-markitdown[onnx]"                 # ONNX backend
pip install "shielded-markitdown[ocr]"                  # PDF rasterize + OCR (needs system tesseract)
```

## Quick start

```python
from shielded_markitdown import SafeMarkItDown, SanitizeConfig

guard = SafeMarkItDown(config=SanitizeConfig())
result = guard.convert("untrusted_homework.pdf")

print(result.clean_markdown)
print(result.audit_events)   # sanitize / normalize / scan trail
```

### Enable prompt-injection scanning

```python
config = SanitizeConfig(
    enable_scan=True,
    on_injection="redact",   # or "raise"
    risk_threshold=0.85,
)
result = SafeMarkItDown(config=config).convert("untrusted.docx")

print(result.risk_score, result.redacted)
```

Scanning uses Llama Prompt Guard 2 86M by default, from an ungated community
mirror (`project-free-llama/Llama-Prompt-Guard-2-86M`), so no Hugging Face login
is required. Use `SanitizeConfig(scanner_model=...)` (or `--scanner-model`) to
pick the 22M mirror or the official, gated models.

> Meta only validated Prompt Guard 2 for English, French, German, Hindi, Italian,
> Portuguese, Spanish and Thai. Detection in other languages (for example
> Chinese) may be ineffective; for those documents the sanitization and
> normalization layers are the primary defense.

### Bring your own scanner

Anything with a `.score(text) -> float` method works:

```python
class MyScanner:
    def score(self, text: str) -> float:
        return 0.0

guard = SafeMarkItDown(scanner=MyScanner())
```

### CLI

```bash
shielded-markitdown untrusted_homework.pdf > clean.md

# Machine-readable output
shielded-markitdown untrusted_homework.pdf --json | jq .risk_score

# Read from stdin and scan, redacting flagged regions
cat deck.pptx | shielded-markitdown - --format pptx --enable-scan --on-injection redact
```

Exit codes: `0` success, `1` error, `2` unsafe content (in `raise` mode).

## Security model

- Sanitization is fail-closed. If a sanitizer is registered for a format but its dependency is missing, conversion raises rather than emitting unsanitized output.
- Scanning is opt-in. Set `enable_scan=True` (requires the `[guard]` extra) or inject a `PromptScanner`.
- `on_injection="raise"` raises `UnsafeContentError` (carrying `.score` and `.events`). `"redact"` replaces flagged regions with `redaction_marker`, merging overlapping ranges so nothing is duplicated.

## Known limitations

- **Scanner language coverage.** Meta only validated Prompt Guard 2 for English,
  French, German, Hindi, Italian, Portuguese, Spanish and Thai. Detection for
  other languages (e.g. Chinese) may be ineffective; those documents rely on the
  sanitization and normalization layers. See the note under
  [prompt-injection scanning](#enable-prompt-injection-scanning).
- **Scanner recall is finite.** Prompt Guard 2 is small and fast but can be
  evaded. A low score means "not obviously malicious", not "safe".
- **Scanning only sees extracted text.** Content that MarkItDown cannot extract is
  neither scanned nor redacted.
- **Format coverage.** Dedicated sanitizers exist for `.pdf`, `.docx`, `.pptx`
  and `.xlsx` only. Other formats (HTML, EPUB, plain text, archives, …) are
  converted without format-level sanitization and are annotated with
  `sanitize: skipped`.
- **Office hidden-text detection is narrow.** OOXML sanitization removes
  `w:vanish` hidden runs, tracked changes, comments and external relationships,
  but does **not** remove text that is merely white-coloured inside Word,
  PowerPoint or Excel documents.
- **PDF hidden-text detection is heuristic.** Low-contrast and occluded text is
  found by rendering each page. Rotated pages, very small spans and pure
  punctuation are kept (fail-open), and text drawn outside its reported bounding
  box or inside annotation appearance streams may be missed.
- **OCR is lossy.** `pdf_rasterize` trades document structure and fidelity for
  visual equivalence, needs the system `tesseract` binary, and is only as good as
  the installed language packs.
- **Archive contents are not sanitized.** `.zip` and similar inputs are not
  unpacked and sanitized member by member.
- **Spreadsheet formulas are not recalculated.** XLSX external references are
  removed, but formula text is left as-is and not evaluated.
- **Redaction granularity.** Redaction is applied to flagged chunks or sentences,
  not to individual characters, so a sentence may be removed as a whole.
- **Thresholds are heuristics.** Contrast, ink and sentence/chunk splitting are
  tunable heuristics; results vary by document and may need tuning.
- **Not a sandbox.** Parsing and rendering happen in-process, so a malicious
  document can still exploit parser bugs. Run untrusted input in a constrained
  worker if you need isolation.
- **Upstream parser risk.** Behaviour depends on MarkItDown, PyMuPDF, python-docx,
  python-pptx, openpyxl and their parsers; vulnerabilities there propagate.
- **Model availability.** The default scanner uses a community mirror, is
  downloaded on first use (~1 GB) and needs network access unless cached or
  `scanner_local_files_only` is set. Mirrors can change or disappear.
- **ONNX export is experimental.** `shielded-markitdown-export-onnx` is
  best-effort and not exercised in CI.

## Development

```bash
uv sync --extra dev --extra pdf --extra docx
uv run pytest
uv run ruff check .
uv run mypy src
```

## Roadmap

- [x] Token-aware chunking
- [x] `.pptx` / `.xlsx` sanitizers
- [x] Richer CLI (`--json`, stdin, config flags, exit codes)
- [ ] Optional PDF rasterize + OCR fallback
- [ ] ONNX Prompt Guard export

## Contributing

Contributions, issues and feature requests are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md).
Please report security issues privately per [`SECURITY.md`](SECURITY.md).

## License

Released under the [Apache-2.0 License](LICENSE).
