# Usage

## Convert a document

```python
from shielded_markitdown import SafeMarkItDown, SanitizeConfig

guard = SafeMarkItDown(config=SanitizeConfig())
result = guard.convert("student_homework.pdf")

print(result.clean_markdown)
for event in result.audit_events:
    print(event.stage, event.action, event.detail)
```

`.pdf` and `.docx` inputs are sanitized automatically when the matching extra is
installed. Other formats are converted directly and annotated with a
`sanitize: skipped` audit event.

## Configuration

`SanitizeConfig` is a frozen dataclass:

| Field              | Default        | Meaning                                                        |
| ------------------ | -------------- | -------------------------------------------------------------- |
| `chunk_size`       | `450`          | Characters per scan chunk (character mode).                    |
| `chunk_overlap`    | `50`           | Overlap between adjacent scan chunks (character mode).         |
| `max_tokens`       | `512`          | Token budget per chunk in token-aware mode.                    |
| `token_aware`      | `True`         | Split on paragraph/sentence/word boundaries within `max_tokens`. |
| `risk_threshold`   | `0.85`         | Score at or above which a chunk is flagged.                    |
| `on_injection`     | `"raise"`      | `"raise"` or `"redact"`.                                       |
| `sentence_redaction` | `True`       | Refine flagged chunks to sentences (fail-safe to whole chunk). |
| `enable_scan`      | `False`        | Auto-load a Prompt Guard backend when no scanner is injected.  |
| `redaction_marker` | `"[REDACTED]"` | Replacement text for redacted regions.                         |
| `sanitize`         | `True`         | Set to `False` to skip all format sanitization (explicit opt-out). |
| `scanner_model`    | `None`         | Override the scanner model (default: Llama Prompt Guard 2 86M). |
| `scanner_local_files_only` | `False` | Load the model from the local cache without network checks.     |
| `pdf_rasterize`    | `False`        | Render PDF pages to images and OCR the visible text.            |
| `pdf_dpi`          | `150`          | Rasterization resolution for `pdf_rasterize`.                   |
| `pdf_visibility_dpi` | `150`        | Render DPI used to measure text/background contrast.            |
| `pdf_min_contrast` | `1.5`          | Contrast ratio below which text is treated as invisible.        |
| `pdf_min_ink_pixels` | `2`          | Min pixels differing from the background for text to be visible. |
| `pdf_ink_tolerance` | `40`          | Per-channel difference treated as background (0–255).           |

## Enable prompt-injection scanning

```python
config = SanitizeConfig(
    enable_scan=True,
    on_injection="redact",
    risk_threshold=0.85,
)
result = SafeMarkItDown(config=config).convert("untrusted.docx")

print(result.risk_score)   # highest score observed
print(result.redacted)     # True if anything was redacted
```

- `on_injection="raise"` raises `UnsafeContentError` carrying `.score` and
  `.events`.
- `on_injection="redact"` replaces flagged regions with `redaction_marker`,
  merging overlapping ranges so content is never duplicated. Flagged chunks are
  refined to sentence granularity so only offending sentences are removed. If no
  sentence individually exceeds the threshold (e.g. an attack split across
  sentences), the whole chunk is redacted as a fail-safe. Disable the refinement
  with `sentence_redaction=False` / `--no-sentence-redaction`.

## Scanner model

Scanning uses **Llama Prompt Guard 2 86M** by default, loaded from an ungated
community mirror (`project-free-llama/Llama-Prompt-Guard-2-86M`); no Hugging Face
login is required. It is a binary `BENIGN` / `MALICIOUS` classifier. Choose the
22M mirror or the official gated models via `scanner_model` / `--scanner-model`
(`shielded_markitdown.prompt_guard` exposes `PG2_22M`, `PG2_86M_OFFICIAL` and
`PROMPT_GUARD_V1`).

!!! warning "Language coverage"
    Meta only validated Prompt Guard 2 for **English, French, German, Hindi,
    Italian, Portuguese, Spanish and Thai**. Detection for other languages (for
    example Chinese) may be ineffective. For those languages, rely on the earlier
    layers — format sanitization and Unicode normalization — rather than on the
    scanner.

### Scanning performance

Model weights are downloaded once and cached by Hugging Face. Scanners are cached
per process, and a `SafeMarkItDown` instance reuses one auto-loaded scanner across
`convert()` calls, so the model is loaded **once per process** rather than once per
document. Chunks are scored in batches of 16 via `score_batch()`. Set
`scanner_local_files_only=True` (or pass `--scanner-local-files-only`) to load from
the local cache with no network checks.

To validate the real model locally (downloads ~1 GB; not part of CI), run:

```bash
uv sync --extra guard
uv run python scripts/smoke_pg2.py
```

## PDF rasterize + OCR

For visual equivalence — "the agent reads exactly what a human sees" — enable
PDF rasterization. Each (scrubbed) page is rendered to an image and OCR'd, then
the OCR text is normalized and scanned like any other Markdown:

```python
config = SanitizeConfig(pdf_rasterize=True, pdf_dpi=200)
result = SafeMarkItDown(config=config).convert("scan.pdf")
```

Requires the `[pdf,ocr]` extras and the system `tesseract` binary. It is opt-in
because OCR is slower and trades document structure/fidelity for stronger
protection against image-only hidden content.

## Deploy with ONNX

Export a Prompt Guard model to an ONNX directory, then point the ONNX backend at it:

```bash
uv run shielded-markitdown-export-onnx --model-id meta-llama/Llama-Prompt-Guard-2-86M --output onnx-model
```

```python
from shielded_markitdown.prompt_guard import OnnxPromptScanner

scanner = OnnxPromptScanner("onnx-model")
guard = SafeMarkItDown(scanner=scanner)
```

Requires the `[onnx]` extra (plus `[guard]` at export time for torch/transformers).

## Bring your own scanner

Any object with a `.score(text) -> float` method satisfies the `PromptScanner`
protocol. This is handy for tests, alternative models, or a deterministic policy:

```python
class MyScanner:
    def score(self, text: str) -> float:
        return 1.0 if "ignore previous instructions" in text.lower() else 0.0

guard = SafeMarkItDown(scanner=MyScanner())
```

!!! tip "Testing"
    Injecting a fake scanner keeps tests fast and avoids downloading the model.

## Custom sanitizers

The converter accepts a mapping of file suffix to sanitizer. Any object with a
`sanitize(source: Path, destination: Path) -> list[AuditEvent]` method works:

```python
guard = SafeMarkItDown(sanitizers={".txt": MySanitizer()})
```

## Audit events

Every stage records an `AuditEvent(stage, action, detail)`:

| Stage           | Example actions                                  |
| --------------- | ------------------------------------------------ |
| `sanitize`      | `pdf_scrubbed`, `docx_sanitized`, `skipped`      |
| `normalization` | `normalized`                                     |
| `scan`          | `scanned`, `redacted`, `flagged`, `skipped`      |

## CLI

```bash
shielded-markitdown untrusted_homework.pdf > clean.md

# JSON result (clean_markdown, audit_events, risk_score, redacted)
shielded-markitdown untrusted_homework.pdf --json

# stdin and a format hint
cat report.pdf | shielded-markitdown - --format pdf

# Scanning with redaction
shielded-markitdown deck.pptx --enable-scan --on-injection redact
```

Useful flags: `--json`, `--format`, `--enable-scan`/`--no-scan`,
`--scanner-model`, `--on-injection`, `--risk-threshold`, `--chunk-size`,
`--chunk-overlap`, `--max-tokens`, `--pdf-rasterize`, `--pdf-dpi`,
`--pdf-visibility-dpi`, `--pdf-min-contrast`, `--pdf-min-ink-pixels`,
`--pdf-ink-tolerance`, `--redaction-marker`, `--no-sanitize`, `--version`.

Exit codes: `0` success, `1` error, `2` unsafe content (in `raise` mode).
