import argparse
import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from shielded_markitdown.__about__ import __version__
from shielded_markitdown.config import SanitizeConfig
from shielded_markitdown.converter import SafeMarkItDown
from shielded_markitdown.exceptions import ShieldedMarkItDownError, UnsafeContentError

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNSAFE = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shielded-markitdown",
        description="Convert a document to agent-safe Markdown.",
    )
    parser.add_argument(
        "source",
        nargs="?",
        default="-",
        help="Path to the document, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit a JSON result object."
    )
    parser.add_argument(
        "--format",
        default="txt",
        help="Extension hint used for stdin input (default: txt).",
    )
    parser.add_argument(
        "--on-injection", choices=["raise", "redact"], default=None
    )
    parser.add_argument(
        "--no-sentence-redaction",
        dest="sentence_redaction",
        action="store_false",
        default=None,
    )
    parser.add_argument("--risk-threshold", type=float, default=None)
    parser.add_argument("--chunk-size", type=int, default=None)
    parser.add_argument("--chunk-overlap", type=int, default=None)
    parser.add_argument("--max-tokens", type=int, default=None)
    parser.add_argument("--scanner-model", default=None)
    parser.add_argument("--scanner-local-files-only", action="store_true")
    parser.add_argument("--pdf-rasterize", action="store_true")
    parser.add_argument("--pdf-dpi", type=int, default=None)
    parser.add_argument("--pdf-visibility-dpi", type=int, default=None)
    parser.add_argument("--pdf-min-contrast", type=float, default=None)
    parser.add_argument("--pdf-min-ink-pixels", type=int, default=None)
    parser.add_argument("--pdf-ink-tolerance", type=int, default=None)
    parser.add_argument("--redaction-marker", default=None)
    parser.add_argument(
        "--no-sanitize",
        action="store_true",
        help="Skip format sanitization (explicit opt-out).",
    )
    scan = parser.add_mutually_exclusive_group()
    scan.add_argument(
        "--enable-scan",
        dest="enable_scan",
        action="store_const",
        const=True,
        default=None,
        help="Enable prompt-injection scanning.",
    )
    scan.add_argument(
        "--no-scan",
        dest="enable_scan",
        action="store_const",
        const=False,
        help="Disable prompt-injection scanning.",
    )
    return parser


def _build_config(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> SanitizeConfig:
    overrides: dict[str, Any] = {}
    if args.on_injection is not None:
        overrides["on_injection"] = args.on_injection
    if args.sentence_redaction is not None:
        overrides["sentence_redaction"] = args.sentence_redaction
    if args.risk_threshold is not None:
        overrides["risk_threshold"] = args.risk_threshold
    if args.chunk_size is not None:
        overrides["chunk_size"] = args.chunk_size
    if args.chunk_overlap is not None:
        overrides["chunk_overlap"] = args.chunk_overlap
    if args.max_tokens is not None:
        overrides["max_tokens"] = args.max_tokens
    if args.scanner_model is not None:
        overrides["scanner_model"] = args.scanner_model
    if args.scanner_local_files_only:
        overrides["scanner_local_files_only"] = True
    if args.pdf_rasterize:
        overrides["pdf_rasterize"] = True
    if args.pdf_dpi is not None:
        overrides["pdf_dpi"] = args.pdf_dpi
    if args.pdf_visibility_dpi is not None:
        overrides["pdf_visibility_dpi"] = args.pdf_visibility_dpi
    if args.pdf_min_contrast is not None:
        overrides["pdf_min_contrast"] = args.pdf_min_contrast
    if args.pdf_min_ink_pixels is not None:
        overrides["pdf_min_ink_pixels"] = args.pdf_min_ink_pixels
    if args.pdf_ink_tolerance is not None:
        overrides["pdf_ink_tolerance"] = args.pdf_ink_tolerance
    if args.redaction_marker is not None:
        overrides["redaction_marker"] = args.redaction_marker
    if args.enable_scan is not None:
        overrides["enable_scan"] = args.enable_scan
    if args.no_sanitize:
        overrides["sanitize"] = False
    try:
        return SanitizeConfig(**overrides)
    except ValueError as error:
        parser.error(str(error))


def _materialize_source(source: str, fmt: str, tmp_dir: Path) -> Path:
    if source != "-":
        return Path(source)
    suffix = fmt if fmt.startswith(".") else f".{fmt}"
    destination = tmp_dir / f"stdin{suffix}"
    destination.write_bytes(sys.stdin.buffer.read())
    return destination


def _write_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    config = _build_config(args, parser)

    try:
        with tempfile.TemporaryDirectory(prefix="shielded-markitdown-cli-") as tmp:
            source = _materialize_source(args.source, args.format, Path(tmp))
            result = SafeMarkItDown(config=config).convert(source)
    except UnsafeContentError as error:
        if args.json:
            _write_json(
                {
                    "error": str(error),
                    "risk_score": error.score,
                    "audit_events": [asdict(event) for event in error.events],
                }
            )
        else:
            print(f"shielded-markitdown: {error}", file=sys.stderr)
        raise SystemExit(EXIT_UNSAFE) from error
    except (OSError, ShieldedMarkItDownError, TypeError) as error:
        if args.json:
            _write_json({"error": str(error)})
        else:
            print(f"shielded-markitdown: {error}", file=sys.stderr)
        raise SystemExit(EXIT_ERROR) from error

    if args.json:
        _write_json(
            {
                "clean_markdown": result.clean_markdown,
                "risk_score": result.risk_score,
                "redacted": result.redacted,
                "audit_events": [asdict(event) for event in result.audit_events],
            }
        )
    else:
        sys.stdout.write(result.clean_markdown)
