from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class SanitizeConfig:
    chunk_size: int = 450
    chunk_overlap: int = 50
    max_tokens: int = 512
    token_aware: bool = True
    risk_threshold: float = 0.85
    on_injection: Literal["raise", "redact"] = "raise"
    sentence_redaction: bool = True
    enable_scan: bool = False
    scanner_model: str | None = None
    scanner_local_files_only: bool = False
    redaction_marker: str = "[REDACTED]"
    sanitize: bool = True
    pdf_rasterize: bool = False
    pdf_dpi: int = 150
    pdf_visibility_dpi: int = 150
    pdf_min_contrast: float = 1.5
    pdf_min_ink_pixels: int = 2
    pdf_ink_tolerance: int = 40

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunk_overlap must be between zero and chunk_size")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be greater than zero")
        if not 0 <= self.risk_threshold <= 1:
            raise ValueError("risk_threshold must be between zero and one")
        if self.on_injection not in {"raise", "redact"}:
            raise ValueError("on_injection must be 'raise' or 'redact'")
        if not isinstance(self.redaction_marker, str) or not self.redaction_marker.strip():
            raise ValueError("redaction_marker must not be empty")
        if self.pdf_dpi <= 0:
            raise ValueError("pdf_dpi must be greater than zero")
        if self.pdf_visibility_dpi <= 0:
            raise ValueError("pdf_visibility_dpi must be greater than zero")
        if self.pdf_min_contrast < 1.0:
            raise ValueError("pdf_min_contrast must be at least 1.0")
        if self.pdf_min_ink_pixels < 0:
            raise ValueError("pdf_min_ink_pixels must not be negative")
        if not 0 <= self.pdf_ink_tolerance <= 255:
            raise ValueError("pdf_ink_tolerance must be between zero and 255")
