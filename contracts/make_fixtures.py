"""Generates the 7 fixtures from the contract models so they can never drift. Run: python -m contracts.make_fixtures"""
from pathlib import Path

from contracts.models import BBox, ExtractionResult, FieldCandidate, Quality

OUT = Path(__file__).parent / "fixtures"
V = "fixture-1"


def f(name, value, p=0.97, raw=0.95, page=1, y=0.1, **kw):
    return FieldCandidate(
        name=name, value=value, raw_text=value, engine="tesseract", raw_confidence=raw, p_correct=p,
        bbox=BBox(page=page, x0=0.1, y0=y, x1=0.4, y1=y + 0.03) if value is not None else None, **kw)


def subjects(marks=((("CS201", "DBMS", "100", "78")), ("CS202", "OS", "100", "81"))):
    out = []
    for i, (code, name, mx, ob) in enumerate(marks):
        y = 0.4 + i * 0.05
        out += [f(f"subjects[{i}].code", code, y=y), f(f"subjects[{i}].name", name, y=y),
                f(f"subjects[{i}].max_marks", mx, y=y), f(f"subjects[{i}].marks_obtained", ob, y=y)]
    return out


def head(roll="24CS012"):
    return [f("institution_name", "Sample Institute of Technology"), f("exam_name", "End Semester Examination"),
            f("student_name", "Asha Patel"), f("roll_number", roll), f("semester", "3"),
            f("academic_year", "2025-26"), f("issue_date", "2026-01-15", p=0.9)]


def tail(total="159", mx="200", pct="79.5", status="PASS"):
    return [f("total_obtained", total), f("total_max", mx), f("percentage", pct), f("result_status", status)]


def doc(doc_id, fields, **kw):
    base = dict(doc_id=doc_id, doc_type="marks_v1", source_file=f"{doc_id}.png", pages=1,
                fields=tuple(fields), pipeline_version=V)
    base.update(kw)
    return ExtractionResult(**base)


fixtures = {
    "clean": doc("c1" * 8, head() + subjects() + tail()),
    "low_confidence": doc("c2" * 8, [x.model_copy(update={"p_correct": 0.41, "raw_confidence": 0.5})
                                      if x.name == "roll_number" else x for x in head() + subjects() + tail()],
                         quality=Quality(blur=18.0, warnings=("low_resolution",))),
    "missing_field": doc("c3" * 8, [x if x.name != "issue_date" else
                                     FieldCandidate(name="issue_date", engine="tesseract", p_correct=None,
                                                    missing_reason="not found on page") for x in head()]
                         + subjects() + tail()),
    "bad_total": doc("c4" * 8, head() + subjects() + tail(total="169", pct="84.5")),
    "duplicate_roll": doc("c5" * 8, head() + subjects() + tail(),
                          ) ,
    "unsupported": doc("c6" * 8, [], doc_type="unsupported"),
    "failed": doc("c7" * 8, [], doc_type="unsupported", pages=0, status="failed", error="corrupt file"),
}
# duplicate_roll: same roll appears twice with different readings
dr = [x for x in head() + subjects() + tail()]
dr[3] = dr[3].model_copy(update={"alternatives": ("24CS021",)})
fixtures["duplicate_roll"] = doc("c5" * 8, dr + [f("roll_number", "24CS021", y=0.9)])

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, r in fixtures.items():
        (OUT / f"{name}.json").write_text(r.model_dump_json(indent=2))
    print("wrote", len(fixtures), "fixtures")
