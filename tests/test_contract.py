import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from contracts.models import ExtractionResult, FieldCandidate

FIX = sorted((Path(__file__).parent.parent / "contracts" / "fixtures").glob("*.json"))
EXPECTED = {"clean", "low_confidence", "missing_field", "bad_total", "duplicate_roll", "unsupported", "failed"}


def test_all_seven_fixtures_present():
    assert {p.stem for p in FIX} == EXPECTED


@pytest.mark.parametrize("path", FIX, ids=lambda p: p.stem)
def test_fixture_validates(path):
    ExtractionResult.model_validate_json(path.read_text())


def test_extra_keys_fail():
    data = json.loads(FIX[0].read_text())
    data["surprise"] = 1
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(data)


def test_confidence_range_enforced():
    with pytest.raises(ValidationError):
        FieldCandidate(name="x", engine="e", p_correct=1.5)
