import pytest

from shielded_markitdown import SanitizeConfig


def test_config_defaults() -> None:
    config = SanitizeConfig()
    assert config.enable_scan is False
    assert config.sentence_redaction is True
    assert config.sanitize is True
    assert config.redaction_marker == "[REDACTED]"
    assert config.scanner_model is None
    assert config.scanner_local_files_only is False
    assert config.pdf_rasterize is False
    assert config.pdf_dpi == 150
    assert config.pdf_visibility_dpi == 150
    assert config.pdf_min_contrast == 1.5
    assert config.pdf_min_ink_pixels == 2
    assert config.pdf_ink_tolerance == 40


def test_config_rejects_invalid_min_contrast() -> None:
    with pytest.raises(ValueError, match="pdf_min_contrast"):
        SanitizeConfig(pdf_min_contrast=0.5)


def test_config_rejects_invalid_ink_tolerance() -> None:
    with pytest.raises(ValueError, match="pdf_ink_tolerance"):
        SanitizeConfig(pdf_ink_tolerance=300)


def test_config_rejects_nonpositive_pdf_dpi() -> None:
    with pytest.raises(ValueError, match="pdf_dpi"):
        SanitizeConfig(pdf_dpi=0)


def test_config_rejects_empty_redaction_marker() -> None:
    with pytest.raises(ValueError, match="redaction_marker"):
        SanitizeConfig(redaction_marker="   ")


def test_config_rejects_nonpositive_max_tokens() -> None:
    with pytest.raises(ValueError, match="max_tokens"):
        SanitizeConfig(max_tokens=0)


def test_config_rejects_invalid_on_injection() -> None:
    with pytest.raises(ValueError, match="on_injection"):
        SanitizeConfig(on_injection="ignore")  # type: ignore[arg-type]
