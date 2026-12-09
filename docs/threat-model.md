# Threat model

`shielded-markitdown` targets **document-borne attacks against LLM agents**: a
document that looks benign to a human, but carries content crafted to manipulate
the model that later reads it.

## Defended threats

| Threat                         | Vector                                              | Defense                                          |
| ------------------------------ | --------------------------------------------------- | ------------------------------------------------ |
| Hidden text                    | invisible / white-on-white text in a PDF            | `scrub(hidden_text=True)` + rendered contrast check |
| Occluded text                  | text covered by an opaque shape or image            | rendered ink-visibility check                     |
| Image-only hidden text         | text baked into images or overlapping content       | `pdf_rasterize` + OCR (opt-in)                    |
| Prompt injection               | instructions embedded in the body                   | chunk scan → raise / redact                       |
| Embedded files                 | PDF attachments carrying a second-stage payload     | `scrub(embedded_files, attached_files)`           |
| JavaScript                     | auto-executing PDF JS                               | `scrub(javascript=True)`                          |
| External references            | OOXML images / links (DOCX/PPTX/XLSX) fetching URLs | external `Relationship`s removed                  |
| Cross-workbook references      | XLSX `externalLinks` to other files                 | parts and `externalReferences` removed            |
| Macros                         | `vbaProject.bin` (WORD/PPT/XL)                      | dropped during rebuild                            |
| Tracked changes / hidden runs  | `w:ins`, `w:del`, `w:vanish`                        | stripped                                          |
| Invisible characters           | zero-width, bidi overrides, Unicode tag characters  | NFKC + control-character filter                   |
| Metadata leakage               | author, timestamps, XMP                             | `scrub(metadata, xml_metadata)`                   |

## How each layer contributes

### PDF sanitization

Uses PyMuPDF's `Document.scrub()` to remove hidden text, JavaScript, links,
attachments, embedded files, document metadata and XMP metadata, then drops the
outline/bookmarks and saves with garbage collection so removed objects are
physically purged. Effects that `scrub()` misses are caught by rendering each
page and checking every text span against the **actual rendered background**:

- **Low contrast** — the span colour is too close to the background around it
  (white-on-white, faint text).
- **Occlusion** — the span's region is flat background, i.e. the glyphs are not
  actually painted because an opaque shape or image covers them.

Transparent and render-mode-invisible text is removed too, while visible white
text on a dark background is preserved. Hidden text is removed **before**
conversion, so an injection planted in invisible text never reaches the Markdown.

### DOCX sanitization

A `.docx` is a ZIP of XML parts. The sanitizer rebuilds the package, dropping
macro and embedding parts, stripping external relationships, removing hidden
runs, tracked changes and comment references, and unwrapping external
hyperlinks. All XML is parsed with `defusedxml` to block entity-expansion and
external-entity attacks.

### Normalization

Markdown is normalized to `NFKC` and stripped of zero-width, bidirectional
override and Unicode tag characters — a common trick to hide instructions from
humans while keeping them machine-readable.

### Prompt-injection scanning

The normalized text is chunked and each chunk is scored. Chunks at or above
`risk_threshold` cause either an `UnsafeContentError` or redaction. Because
whole-document context can be large, scanning operates per chunk. The default
scanner is Llama Prompt Guard 2 86M, a binary `BENIGN` / `MALICIOUS` classifier.

## Limitations

- **Not a sandbox.** Rendering and parsing still happen in-process; run untrusted
  input in a constrained worker if you need isolation.
- **Scanner recall is finite.** The default backend is Meta *Prompt Guard*, which
  is small and fast but can be evaded. Treat a low score as "not obviously
  malicious", not "safe".
- **Scanner language coverage is limited.** Meta validated Prompt Guard 2 for
  English, French, German, Hindi, Italian, Portuguese, Spanish and Thai only.
  Detection for other languages (e.g. Chinese) may be ineffective, so those
  documents depend primarily on sanitization and normalization.
- **Occlusion detection is heuristic.** Text covered by an opaque shape or image
  is detected from the rendered page; very small spans, pure punctuation and
  rotated pages are kept (fail-open) to avoid removing visible content.
- **Text extraction is lossy.** Content hidden by rendering tricks that survive
  `scrub()` may still reach the converter depending on the format.
- **Formats are limited.** Only `.pdf` and `.docx` have dedicated sanitizers today.
- **Model download.** Enabling the guard backend downloads the model on first use.

## Reporting

Found a bypass? Please follow the private disclosure process in
[SECURITY.md](https://github.com/andyyy0797/shielded-markitdown/blob/main/SECURITY.md).
