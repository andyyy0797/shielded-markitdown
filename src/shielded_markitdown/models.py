from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AuditEvent:
    stage: str
    action: str
    detail: str


@dataclass(frozen=True, slots=True)
class ConversionResult:
    clean_markdown: str
    audit_events: list[AuditEvent] = field(default_factory=list)
    risk_score: float | None = None
    redacted: bool = False
