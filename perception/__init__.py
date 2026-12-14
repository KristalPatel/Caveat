"""Perception package (A). Public API: process(path) -> ExtractionResult."""
from pathlib import Path

from contracts.models import ExtractionResult
from perception.intake import check_file

PIPELINE_VERSION = "0.0.1-skeleton"


def process(path: str | Path) -> ExtractionResult:
    """Never raises. Failures come back as status='failed' with a reason."""
    try:
        intake = check_file(path)
        if not intake.ok:
            return ExtractionResult(
                doc_id=intake.doc_id or "0" * 16, doc_type="unsupported",
                source_file=Path(path).name, pages=0, status="failed",
                error=intake.error, pipeline_version=PIPELINE_VERSION)
        # TODO Day 4-5: S1 render+clean, S2 OCR -> parse -> confidence
        return ExtractionResult(
            doc_id=intake.doc_id, doc_type="unsupported", source_file=Path(path).name,
            pages=0, status="failed", error="extraction not implemented yet",
            pipeline_version=PIPELINE_VERSION)
    except Exception as e:  # fail-safe: anything unexpected goes to a human
        return ExtractionResult(
            doc_id="0" * 16, doc_type="unsupported", source_file=str(Path(path).name),
            pages=0, status="failed", error=f"internal error: {type(e).__name__}",
            pipeline_version=PIPELINE_VERSION)
