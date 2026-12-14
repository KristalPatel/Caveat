from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BBox(Strict):
    page: int = Field(ge=1)
    x0: float
    y0: float
    x1: float
    y1: float


class OCRToken(Strict):
    text: str
    bbox: BBox
    engine: str
    raw_confidence: Optional[float] = Field(default=None, ge=0, le=1)


class FieldCandidate(Strict):
    name: str                       # e.g. "roll_number", "subjects[0].marks_obtained"
    value: Optional[str] = None     # normalised; None = missing or unreadable
    raw_text: Optional[str] = None  # exactly what OCR read
    bbox: Optional[BBox] = None
    engine: str
    raw_confidence: Optional[float] = Field(default=None, ge=0, le=1)
    p_correct: Optional[float] = Field(default=None, ge=0, le=1)  # A only
    features: dict[str, float] = {}
    alternatives: tuple[str, ...] = ()  # other readings or duplicates
    missing_reason: Optional[str] = None


class Quality(Strict):
    blur: Optional[float] = None
    skew_degrees: Optional[float] = None
    min_side_px: Optional[int] = None
    warnings: tuple[str, ...] = ()


class ExtractionResult(Strict):
    schema_version: str = SCHEMA_VERSION
    doc_id: str
    doc_type: str                   # "marks_v1", "credit_v1", "unsupported"
    source_file: str
    pages: int = Field(ge=0)
    status: Literal["ok", "failed"] = "ok"
    error: Optional[str] = None
    fields: tuple[FieldCandidate, ...] = ()
    quality: Quality = Quality()
    transforms: tuple[str, ...] = ()
    pipeline_version: str


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"   # sends to review
    BLOCKING = "blocking" # sends to review, highlighted
    FATAL = "fatal"       # rejects


class ValidationResult(Strict):
    rule_id: str
    status: Literal["passed", "failed", "not_run"]
    severity: Severity
    fields: tuple[str, ...] = ()
    message: str
    evidence: dict[str, str] = {}


class Conflict(Strict):
    kind: Literal["within_document", "across_documents", "across_versions"]
    fields: tuple[str, ...]
    values: tuple[str, ...]
    doc_ids: tuple[str, ...]
    message: str


class DecisionStatus(str, Enum):
    AUTO_ACCEPT = "AUTO_ACCEPT"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    REJECTED = "REJECTED"


class Decision(Strict):
    status: DecisionStatus
    reasons: tuple[str, ...]
    flagged_fields: tuple[str, ...] = ()
    policy_version: str


class Assessment(Strict):
    schema_version: str = SCHEMA_VERSION
    doc_id: str
    validations: tuple[ValidationResult, ...]
    conflicts: tuple[Conflict, ...]
    decision: Decision
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
