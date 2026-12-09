from pathlib import Path
from typing import Protocol

from shielded_markitdown.models import AuditEvent


class DocumentSanitizer(Protocol):
    def sanitize(self, source: Path, destination: Path) -> list[AuditEvent]: ...
