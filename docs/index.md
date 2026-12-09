# Shielded MarkItDown

**A security-focused preprocessing layer for [MarkItDown](https://github.com/microsoft/markitdown).**
Turn untrusted documents into agent-safe Markdown.

[Get started](installation.md){ .md-button .md-button--primary }
[Usage](usage.md){ .md-button }

---

## Why

Document converters turn PDFs and Office files into Markdown without
distinguishing visible content from hidden content. Text can be painted white on
white, drawn underneath a shape, or carry instructions aimed at the model that
later reads the output.

`shielded-markitdown` runs conversion through format sanitization, Unicode
normalization and optional prompt-injection scanning, and records each step as an
audit event.

This is a defense-in-depth layer, not a guarantee. It reduces a class of
document-borne attacks; it does not replace sandboxing or least-privilege agent
design.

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

- Format sanitization for PDF, DOCX, PPTX and XLSX: hidden text, macros,
  embedded objects, external links and metadata.
- Optional PDF rasterize + OCR for visual equivalence (opt-in; needs Tesseract).
- Unicode NFKC normalization plus removal of zero-width, bidi-control and
  Unicode-tag characters.
- Optional prompt-injection scanning with Llama Prompt Guard 2, either raising or
  redacting.
- Structured audit events for every stage.
- Fail-closed sanitization: a missing sanitizer dependency raises instead of
  passing unsanitized output.
- Pluggable converter, sanitizers and scanner.

## Quick start

```python
from shielded_markitdown import SafeMarkItDown, SanitizeConfig

guard = SafeMarkItDown(config=SanitizeConfig())
result = guard.convert("untrusted_homework.pdf")

print(result.clean_markdown)
print(result.audit_events)
```

## Explore

- [Installation](installation.md) — packages, extras and requirements.
- [Usage](usage.md) — configuration, scanning, redaction and the CLI.
- [Threat model](threat-model.md) — what is defended and what is not.
- [Design](design.md) — pipeline internals and trade-offs.
- [API reference](api.md) — generated from the source.
