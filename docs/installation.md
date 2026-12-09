# Installation

## Requirements

- Python **3.11 – 3.13**
- [MarkItDown](https://pypi.org/project/markitdown/) (installed automatically)

## Install

=== "pip"

    ```bash
    pip install shielded-markitdown
    ```

=== "uv"

    ```bash
    uv add shielded-markitdown
    ```

## Optional extras

Sanitizers and the prompt scanner are optional so the base install stays light.

| Extra   | Enables                                                | Key packages              |
| ------- | ------------------------------------------------------ | ------------------------- |
| `pdf`   | PDF sanitization (hidden text, JS, links, metadata)    | `pymupdf`                 |
| `docx`  | DOCX sanitization (macros, external refs, hidden runs) | `defusedxml`              |
| `pptx`  | PPTX sanitization (macros, embedded objects, links)    | `defusedxml`              |
| `xlsx`  | XLSX sanitization (macros, external links)             | `defusedxml`              |
| `guard` | Prompt Guard scanner                                   | `transformers`, `torch`   |
| `onnx`  | Experimental ONNX prompt-scanning backend              | `optimum[onnxruntime]`    |
| `ocr`   | PDF rasterize + OCR (also needs `pdf`)                 | `pytesseract`             |

```bash
pip install "shielded-markitdown[pdf,docx,pptx,xlsx]"
pip install "shielded-markitdown[guard]"
```

!!! note "OCR system dependency"
    `[ocr]` also needs the system `tesseract` binary:

    - macOS: `brew install tesseract`
    - Debian/Ubuntu: `sudo apt install tesseract-ocr`

!!! note "Fail-closed"
    If a sanitizer is registered for a format but its dependency is missing,
    conversion raises `MissingOptionalDependencyError` rather than emitting
    unsanitized output.

## Verify

```python
import shielded_markitdown

print(shielded_markitdown.__version__)
```

## From source

```bash
git clone https://github.com/andyyy0797/shielded-markitdown.git
cd shielded-markitdown
uv sync --extra dev --extra pdf --extra docx
```
