"""Format-specific preprocessing interfaces and implementations."""

from shielded_markitdown.config import SanitizeConfig
from shielded_markitdown.sanitizers.base import DocumentSanitizer
from shielded_markitdown.sanitizers.docx_sanitizer import DocxSanitizer
from shielded_markitdown.sanitizers.pdf_sanitizer import PdfSanitizer
from shielded_markitdown.sanitizers.pptx_sanitizer import PptxSanitizer
from shielded_markitdown.sanitizers.xlsx_sanitizer import XlsxSanitizer


def default_sanitizer_registry(
    config: SanitizeConfig | None = None,
) -> dict[str, DocumentSanitizer]:
    pdf = PdfSanitizer(
        visibility_dpi=config.pdf_visibility_dpi if config else 150,
        min_contrast=config.pdf_min_contrast if config else 1.5,
        min_ink_pixels=config.pdf_min_ink_pixels if config else 2,
        ink_tolerance=config.pdf_ink_tolerance if config else 40,
    )
    return {
        ".pdf": pdf,
        ".docx": DocxSanitizer(),
        ".pptx": PptxSanitizer(),
        ".xlsx": XlsxSanitizer(),
    }


__all__ = [
    "DocumentSanitizer",
    "DocxSanitizer",
    "PdfSanitizer",
    "PptxSanitizer",
    "XlsxSanitizer",
    "default_sanitizer_registry",
]
