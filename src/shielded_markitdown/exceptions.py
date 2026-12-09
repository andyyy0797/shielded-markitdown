from shielded_markitdown.models import AuditEvent


class ShieldedMarkItDownError(Exception):
    """Base exception for shielded-markitdown."""


class UnsafeContentError(ShieldedMarkItDownError):
    """Raised when a configured scanner detects unsafe content."""

    def __init__(
        self,
        message: str,
        *,
        score: float | None = None,
        events: list[AuditEvent] | None = None,
    ) -> None:
        super().__init__(message)
        self.score: float | None = score
        self.events: list[AuditEvent] = events or []


class MissingOptionalDependencyError(ShieldedMarkItDownError):
    """Raised when an optional feature's dependencies are unavailable."""
