# Design

## Pipeline

```mermaid
flowchart TD
    S[Input path] --> P{config.sanitize and<br/>sanitizer for suffix?}
    P -->|yes| T[sanitizer.sanitize to temp file]
    P -->|no| U[record sanitize=skipped]
    T --> C[MarkItDown.convert]
    U --> C
    C --> N[normalize_markdown]
    N --> Q{scanner available?}
    Q -->|no| R[record scan=skipped]
    Q -->|yes| K[chunk + score each chunk]
    K -->|below threshold| R2[record scan=scanned]
    K -->|flagged, raise| E[raise UnsafeContentError]
    K -->|flagged, redact| D[merge ranges + redact]
    R --> O[ConversionResult]
    R2 --> O
    D --> O
```

## Module map

| Module                              | Responsibility                                         |
| ----------------------------------- | ------------------------------------------------------ |
| `converter.py`                      | Orchestrates the pipeline; owns `SafeMarkItDown`.      |
| `config.py`                         | `SanitizeConfig` validation.                           |
| `models.py`                         | `AuditEvent`, `ConversionResult`.                      |
| `normalizer.py`                     | NFKC + invisible-character removal.                    |
| `chunking.py`                       | `iter_spans`, `split_text`, `merge_ranges`.            |
| `prompt_guard.py`                   | `PromptScanner` protocol + transformers / ONNX impls.  |
| `sanitizers/pdf_sanitizer.py`       | PyMuPDF `scrub()` wrapper.                             |
| `sanitizers/docx_sanitizer.py`      | OOXML package rebuild.                                 |
| `exceptions.py`                     | Error hierarchy.                                       |

## Key decisions

### Sanitization is fail-closed, scanning is opt-in

The two optional stages have opposite defaults on purpose:

- **Sanitization** protects against structural attacks (payloads, scripts,
  external fetches). If a format has a sanitizer but the dependency is missing,
  the converter **raises** rather than silently producing unsanitized output.
- **Scanning** depends on a heavyweight model (`torch` + `transformers`). It is
  **opt-in** so a base install stays light and predictable; enabling it is an
  explicit decision, and a missing backend raises when requested.

### Redaction merges ranges

Chunks overlap, so two flagged chunks can cover the same characters. Instead of
redacting each chunk independently (which would duplicate surrounding text), the
converter collects the dangerous `(start, end)` ranges and merges overlapping or
adjacent ones before rebuilding the string. See
[`merge_ranges`][shielded_markitdown.chunking.merge_ranges].

### Temp-file handoff between sanitizer and converter

Sanitizers write a cleaned artifact to a temporary file, and MarkItDown converts
*that*. This keeps the sanitizers format-specific and lets the converter treat
them as uniform black boxes. The temp directory is scoped to a single
`convert()` call.

### Structured auditing

Every stage appends `AuditEvent(stage, action, detail)`. Consumers can log, render
or gate on this trail — for example, refusing to pass output to a model if the
run recorded a `flagged` event.

## Extension points

- **Converter**: pass any object with `convert(source) -> object` that exposes a
  string `.markdown`.
- **Sanitizers**: pass a `{suffix: sanitizer}` mapping to `SafeMarkItDown`.
- **Scanner**: pass any object with `.score(text) -> float`.

## Roadmap

- Token-aware chunking (respect the model's 512-token window).
- Optional PDF rasterize + OCR fallback.
- `.xlsx` / `.pptx` sanitizers.
- Richer CLI (`--json`, stdin, `--no-scan`).
- ONNX Prompt Guard export.
