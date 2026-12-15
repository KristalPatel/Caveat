import json

from bench import metrics as m
from bench import run


def doc(pred, decision="AUTO_ACCEPT", group="g"):
    return {
        "doc_id": group,
        "group_id": group,
        "labels": {
            "roll_number": {"value": "24CS012", "state": "present"},
            "issue_date": {"value": None, "state": "missing"},
        },
        "predicted": pred,
        "decision": decision,
        "expected_decision": "AUTO_ACCEPT",
        "planted_issues": [],
        "found_issues": [],
        "p_correct": {},
        "has_prediction": True,
        "category": "clean",
    }


GOOD = doc({"roll_number": "24cs012 "})
BAD = doc({"roll_number": "24CS017"}, group="h")
HELD = doc({"roll_number": "24CS012"}, "NEEDS_REVIEW", "i")


def test_field_metrics_by_hand():
    assert m.field_exact_match([GOOD, BAD]) == 3 / 4
    assert m.cer([GOOD, BAD]) == 1 / 14


def test_extra_prediction_is_a_silent_error_and_lowers_field_exact_match():
    extra = doc({"roll_number": "24CS012", "sgpa": "9"})
    assert m.silent_error_counts([extra]) == (1, 1)
    # Two labelled fields are correct, but the unlabelled non-empty sgpa is wrong.
    assert m.field_exact_match([extra]) == 2 / 3


def test_unexpected_empty_prediction_is_not_counted_as_an_error():
    extra = doc({"roll_number": "24CS012", "sgpa": None})
    assert m.field_exact_match([extra]) == 1.0


def test_decision_metrics():
    docs = [GOOD, BAD, HELD]
    assert m.silent_error_rate(docs) == 0.5
    assert m.automation_rate(docs) == 2 / 3
    assert m.unnecessary_review_rate(docs) == 0.5


def test_empty_denominators():
    assert m.silent_error_rate([HELD]) == m.NA
    assert m.field_exact_match([]) == m.NA
    assert m.precision_recall(set(), {1}) == (m.NA, 0.0)


def test_calibration_by_hand():
    pairs = [(0.9, True), (0.9, False)]
    assert abs(m.ece(pairs) - 0.4) < 1e-9
    assert abs(m.brier(pairs) - 0.41) < 1e-9
    assert m.risk_coverage([(0.9, True), (0.5, False)]) == [(0.5, 0.0), (1.0, 0.5)]
    assert m.risk_coverage([]) == []


def test_latency_and_bootstrap():
    assert m.latency([1, 2, 3, 10]) == {"median": 2.5, "p95": 10}
    assert m.bootstrap_ci([GOOD, GOOD], m.automation_rate, n=50) == (1.0, 1.0)


def test_report_includes_issue_precision_recall():
    sample = doc({"roll_number": "24CS012"})
    sample["planted_issues"] = [
        {"rule_id": "R-ARITH-01", "fields": ["total_obtained"]},
        {"rule_id": "R-RANGE-01", "fields": ["marks_obtained"]},
    ]
    sample["found_issues"] = [
        {"rule_id": "R-ARITH-01", "fields": ["total_obtained"]},
        {"rule_id": "R-FMT-01", "fields": ["roll_number"]},
    ]
    result = run.report([sample], seed=13, bootstrap_samples=25)
    assert result["conflict_precision"]["value"] == 0.5
    assert result["conflict_recall"]["value"] == 0.5
    assert result["conflict_precision"]["ci95"] != m.NA


def test_empty_issue_denominators_return_na():
    result = run.report([GOOD], bootstrap_samples=10)
    assert result["conflict_precision"]["value"] == m.NA
    assert result["conflict_recall"]["value"] == m.NA


def test_shared_normalizer_can_be_injected_into_report():
    sample = doc({"roll_number": "24-CS-012"})
    def normalizer(value):
        if value is None:
            return None
        return str(value).replace("-", "").replace(" ", "").casefold()
    result = run.report([sample], bootstrap_samples=10, normalizer=normalizer)
    assert result["field_exact_match"]["value"] == 1.0


def test_run_end_to_end(tmp_path):
    (tmp_path / "labels").mkdir()
    (tmp_path / "preds").mkdir()
    (tmp_path / "manifest.csv").write_text(
        "doc_id,group_id,split,category\nd1,g1,dev,clean\n", encoding="utf-8"
    )
    (tmp_path / "labels" / "d1.json").write_text(
        json.dumps({
            "fields": GOOD["labels"],
            "planted_issues": [{"rule_id": "R-ARITH-01", "fields": ["total_obtained"]}],
        }), encoding="utf-8"
    )
    (tmp_path / "preds" / "d1.json").write_text(
        json.dumps({
            "extraction": {"fields": [{"name": "roll_number", "value": "24CS012",
                                         "p_correct": 0.99}], "pages": 1},
            "assessment": {"decision": {"status": "NEEDS_REVIEW"}, "validations": [
                {"rule_id": "R-ARITH-01", "status": "failed", "fields": ["total_obtained"]}
            ]},
            "seconds": 1.2,
        }), encoding="utf-8"
    )
    run.main(["--manifest", str(tmp_path / "manifest.csv"), "--labels", str(tmp_path / "labels"),
              "--predictions", str(tmp_path / "preds"), "--out", str(tmp_path / "out"),
              "--seed", "17", "--bootstrap-samples", "20"])
    saved = json.loads(next((tmp_path / "out").glob("dev_*.json")).read_text(encoding="utf-8"))
    assert saved["overall"]["missing_predictions"] == 0
    assert saved["overall"]["conflict_precision"]["value"] == 1.0
    assert saved["overall"]["conflict_recall"]["value"] == 1.0
    assert saved["evaluation"] == {"seed": 17, "bootstrap_samples": 20}
    assert saved["runtime"]["python_version"]
    assert "pydantic" in saved["runtime"]["packages"]
