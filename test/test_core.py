from types import SimpleNamespace

import pytest

from shielded_markitdown import SafeMarkItDown, SanitizeConfig
from shielded_markitdown.chunking import split_text
from shielded_markitdown.normalizer import normalize_markdown


def test_config_rejects_invalid_chunk_overlap() -> None:
    with pytest.raises(ValueError, match="chunk_overlap"):
        SanitizeConfig(chunk_size=10, chunk_overlap=10)


def test_normalize_markdown_removes_invisible_characters() -> None:
    assert normalize_markdown("Ａ\u200bB\U000e0001") == "AB"


def test_split_text_preserves_configured_overlap() -> None:
    assert list(split_text("abcdefgh", chunk_size=5, chunk_overlap=2)) == [
        "abcde",
        "defgh",
    ]


def test_convert_normalizes_output_and_records_audit_event() -> None:
    converter = SimpleNamespace(convert=lambda source: SimpleNamespace(markdown="Ａ\u200bB"))

    result = SafeMarkItDown(converter=converter).convert("document.txt")

    assert result.clean_markdown == "AB"
    normalization_events = [e for e in result.audit_events if e.stage == "normalization"]
    assert [event.action for event in normalization_events] == ["normalized"]


def test_convert_does_not_add_event_when_output_is_unchanged() -> None:
    converter = SimpleNamespace(convert=lambda source: SimpleNamespace(markdown="plain text"))

    result = SafeMarkItDown(converter=converter).convert("document.txt")

    assert result.clean_markdown == "plain text"
    assert [e for e in result.audit_events if e.stage == "normalization"] == []
