"""Score saved predictions against labels.

python -m bench.run --split dev --predictions bench/predictions --seed 17

Each prediction file is <doc_id>.json:
{"extraction": ExtractionResult, "assessment": Assessment, "seconds": 1.2}
A labelled document with no prediction file counts as all fields missing,
sent to review, with no detected issues.
"""

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from functools import partial
from importlib import metadata
from pathlib import Path

from bench import metrics

TRACKED_PACKAGES = {
    "nebula-veritas": "nebula-veritas",
    "pydantic": "pydantic",
    "PyYAML": "PyYAML",
    "rapidfuzz": "rapidfuzz",
    "streamlit": "streamlit",
    "pypdfium2": "pypdfium2",
    "pytest": "pytest",
    "ruff": "ruff",
}


def _package_versions() -> dict[str, str]:
    versions = {}
    for display_name, distribution in TRACKED_PACKAGES.items():
        try:
            versions[display_name] = metadata.version(distribution)
        except metadata.PackageNotFoundError:
            versions[display_name] = "not-installed"
    return versions


def runtime_metadata() -> dict:
    """Capture reproducibility context without assuming a specific OS or CPU."""
    return {
        "python": sys.version,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine() or "unknown",
        "processor": platform.processor() or "unknown",
        "cpu_count": os.cpu_count(),
        "packages": _package_versions(),
    }


def _issue_keys(doc_key: str, issues: list[dict]) -> set[tuple[str, str, tuple[str, ...]]]:
    """Canonical per-document issue identity based on rule ID and affected fields."""
    found = set()
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        rule_id = issue.get("rule_id")
        fields = issue.get("fields", [])
        if not isinstance(rule_id, str) or not rule_id.strip():
            continue
        if not isinstance(fields, (list, tuple)) or any(not isinstance(f, str) for f in fields):
            continue
        found.add((doc_key, rule_id.strip(), tuple(sorted(set(fields)))))
    return found


def _issue_detection_metrics(docs: list[dict]) -> tuple[float | str, float | str]:
    """Compare planted labels with failed validation results, preserving bootstrap repeats."""
    planted_issues = set()
    found_issues = set()
    for index, doc in enumerate(docs):
        # Include the sample occurrence so repeated groups in bootstrap samples
        # contribute repeatedly instead of collapsing in a set.
        doc_key = f"{index}:{doc.get('doc_id', 'unknown')}"
        planted_issues.update(_issue_keys(doc_key, doc.get("planted_issues", [])))
        found_issues.update(_issue_keys(doc_key, doc.get("found_issues", [])))
    return metrics.precision_recall(found_issues, planted_issues)


def _conflict_precision(docs: list[dict]):
    return _issue_detection_metrics(docs)[0]


def _conflict_recall(docs: list[dict]):
    return _issue_detection_metrics(docs)[1]


def load_docs(manifest: Path, labels: Path, predictions: Path, split: str) -> list[dict]:
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["split"] == split]
    docs = []
    for row in rows:
        label = json.loads((labels / f"{row['doc_id']}.json").read_text(encoding="utf-8"))
        path = predictions / f"{row['doc_id']}.json"
        pred = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        extraction = pred.get("extraction", {})
        assessment = pred.get("assessment", {})
        fields = extraction.get("fields", [])
        validations = assessment.get("validations", [])
        detected_issues = [
            {"rule_id": item.get("rule_id"), "fields": item.get("fields", [])}
            for item in validations
            if isinstance(item, dict) and item.get("status") == "failed"
        ]
        docs.append(
            {
                "doc_id": row["doc_id"],
                "group_id": row["group_id"],
                "category": row["category"],
                "labels": label["fields"],
                "planted_issues": label.get("planted_issues", []),
                "found_issues": detected_issues,
                "expected_decision": label.get("expected_decision"),
                "predicted": {f["name"]: f.get("value") for f in fields},
                "p_correct": {f["name"]: f.get("p_correct") for f in fields},
                "decision": assessment.get("decision", {}).get("status", "NEEDS_REVIEW"),
                "seconds_per_page": pred["seconds"] / max(extraction.get("pages", 1), 1)
                if "seconds" in pred
                else None,
                "has_prediction": bool(pred),
            }
        )
    return docs


def report(docs: list[dict], seed: int = 0, bootstrap_samples: int = 1000,
           normalizer=metrics.normalise) -> dict:
    """Build metrics; inject the agreed contracts normalizer through ``normalizer``."""
    pairs = []
    for doc in docs:
        outcomes = metrics.field_outcomes(doc["labels"], doc["predicted"], norm=normalizer)
        pairs += [(p, outcomes[n]) for n, p in doc.get("p_correct", {}).items()
                  if p is not None and n in outcomes]

    wrong, accepted = metrics.silent_error_counts(docs, norm=normalizer)
    conflict_precision, conflict_recall = _issue_detection_metrics(docs)
    conflict_precision_ci = metrics.bootstrap_ci(
        docs, _conflict_precision, n=bootstrap_samples, seed=seed,
    )
    conflict_recall_ci = metrics.bootstrap_ci(
        docs, _conflict_recall, n=bootstrap_samples, seed=seed,
    )
    out = {
        "documents": len(docs),
        "missing_predictions": sum(not d.get("has_prediction", False) for d in docs),
        "silent_errors": f"{wrong} of {accepted}",
        "conflict_precision": {"value": conflict_precision, "ci95": conflict_precision_ci},
        "conflict_recall": {"value": conflict_recall, "ci95": conflict_recall_ci},
        "ece": metrics.ece(pairs),
        "brier": metrics.brier(pairs),
        "scored_confidences": len(pairs),
        "risk_coverage": metrics.risk_coverage(pairs),
        "latency_per_page": metrics.latency(
            [d["seconds_per_page"] for d in docs if d.get("seconds_per_page") is not None]
        ),
    }
    for name in ("field_exact_match", "cer", "silent_error_rate", "automation_rate",
                 "unnecessary_review_rate"):
        fn = getattr(metrics, name)
        if name in {"field_exact_match", "cer", "silent_error_rate", "unnecessary_review_rate"}:
            metric_fn = partial(fn, norm=normalizer)
        else:
            metric_fn = fn
        out[name] = {
            "value": metric_fn(docs),
            "ci95": metrics.bootstrap_ci(docs, metric_fn, n=bootstrap_samples, seed=seed),
        }
    return out


def git_hash() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev"], default="dev")
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.csv"))
    parser.add_argument("--labels", type=Path, default=Path("data/labels"))
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("bench/results"))
    parser.add_argument("--seed", type=int, default=0,
                        help="seed for group bootstrap resampling")
    parser.add_argument("--bootstrap-samples", type=int, default=1000,
                        help="number of group bootstrap replicates")
    args = parser.parse_args(argv)
    if args.bootstrap_samples < 1:
        parser.error("--bootstrap-samples must be at least 1")

    docs = load_docs(args.manifest, args.labels, args.predictions, args.split)
    result = {
        "git": git_hash(),
        "split": args.split,
        "evaluation": {"seed": args.seed, "bootstrap_samples": args.bootstrap_samples},
        "runtime": runtime_metadata(),
        "overall": report(docs, seed=args.seed, bootstrap_samples=args.bootstrap_samples),
    }
    result["by_category"] = {
        c: report([d for d in docs if d["category"] == c], seed=args.seed,
                  bootstrap_samples=args.bootstrap_samples)
        for c in sorted({d["category"] for d in docs})
    }
    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = args.out / f"{args.split}_{stamp}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result["overall"].items() if k != "risk_coverage"},
                     indent=2))
    print(f"saved {path}")


if __name__ == "__main__":
    main()
