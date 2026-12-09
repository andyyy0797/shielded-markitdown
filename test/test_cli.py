import io
import json
from pathlib import Path
from typing import Any

import pytest

from shielded_markitdown.cli import main
from shielded_markitdown.exceptions import UnsafeContentError


def test_cli_converts_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "note.txt"
    source.write_text("Hello from the CLI", encoding="utf-8")

    main([str(source)])

    captured = capsys.readouterr()
    assert "Hello from the CLI" in captured.out
    assert captured.err == ""


def test_cli_missing_file_exits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.txt"

    with pytest.raises(SystemExit) as excinfo:
        main([str(missing)])

    assert excinfo.value.code == 1
    assert "shielded-markitdown:" in capsys.readouterr().err


def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])

    assert excinfo.value.code == 0
    assert "usage" in capsys.readouterr().out.lower()


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])

    assert excinfo.value.code == 0
    assert "shielded-markitdown" in capsys.readouterr().out


def test_cli_json_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "note.txt"
    source.write_text("Hello JSON", encoding="utf-8")

    main([str(source), "--json"])

    payload = json.loads(capsys.readouterr().out)
    assert "Hello JSON" in payload["clean_markdown"]
    assert payload["risk_score"] is None
    assert payload["redacted"] is False
    assert isinstance(payload["audit_events"], list)


def test_cli_reads_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(b"Hello stdin"), encoding="utf-8")
    monkeypatch.setattr("sys.stdin", stdin)

    main(["-", "--format", "txt"])

    assert "Hello stdin" in capsys.readouterr().out


def test_cli_invalid_config_exits_two(tmp_path: Path) -> None:
    source = tmp_path / "note.txt"
    source.write_text("x", encoding="utf-8")

    with pytest.raises(SystemExit) as excinfo:
        main([str(source), "--chunk-size", "10"])

    assert excinfo.value.code == 2


def _install_failing_converter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Boom:
        def __init__(self, config: Any = None, **kwargs: Any) -> None:
            self._config = config

        def convert(self, source: Any) -> Any:
            raise UnsafeContentError("flagged content", score=0.99, events=[])

    monkeypatch.setattr("shielded_markitdown.cli.SafeMarkItDown", _Boom)


def test_cli_unsafe_content_exits_two(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "note.txt"
    source.write_text("x", encoding="utf-8")
    _install_failing_converter(monkeypatch)

    with pytest.raises(SystemExit) as excinfo:
        main([str(source)])

    assert excinfo.value.code == 2
    assert "flagged content" in capsys.readouterr().err


def test_cli_json_reports_unsafe_content(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "note.txt"
    source.write_text("x", encoding="utf-8")
    _install_failing_converter(monkeypatch)

    with pytest.raises(SystemExit) as excinfo:
        main([str(source), "--json"])

    assert excinfo.value.code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "flagged content"
    assert payload["risk_score"] == 0.99
