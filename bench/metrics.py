"""Evaluation metrics. A metric with an empty denominator returns ``"n/a"``.

The ``norm`` keyword on comparison functions is the integration seam for the
shared ``contracts.normalize`` implementation. Until that module is agreed
and merged, the conservative local normaliser below is used.
"""

import math
import random
import statistics
from collections.abc import Callable
from typing import Any

NA = "n/a"
Normalizer = Callable[[Any], Any]


def normalise(value):
    """Temporary text normaliser; inject the shared contract normaliser via ``norm=``."""
    if value is None:
        return None
    return " ".join(str(value).split()).casefold()


def ratio(num, den):
    return num / den if den else NA


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def field_outcomes(labels: dict, predicted: dict, norm: Normalizer = normalise) -> dict[str, bool]:
    """Return correctness for every labelled field and every unexpected prediction.

    A missing or unreadable field is correct only if nothing was predicted.
    A non-empty prediction for a field absent from the label is an error and is
    included in field-exact-match's denominator.
    """
    out = {}
    for name, label in labels.items():
        expected = label["value"] if label["state"] == "present" else None
        out[name] = norm(predicted.get(name)) == norm(expected)
    for name, value in predicted.items():
        if name not in labels and value is not None:
            out[name] = False
    return out


def field_exact_match(docs, norm: Normalizer = normalise):
    """Correct field outcomes / all labelled and unexpected non-empty predictions."""
    hits = total = 0
    for doc in docs:
        outcomes = field_outcomes(doc["labels"], doc["predicted"], norm)
        hits += sum(outcomes.values())
        total += len(outcomes)
    return ratio(hits, total)


def cer(docs, norm: Normalizer = normalise):
    edits = chars = 0
    for doc in docs:
        for name, label in doc["labels"].items():
            if label["state"] != "present":
                continue
            ref = norm(label["value"]) or ""
            edits += edit_distance(ref, norm(doc["predicted"].get(name)) or "")
            chars += len(ref)
    return ratio(edits, chars)


def _accepted(doc):
    return doc["decision"] == "AUTO_ACCEPT"


def silent_error_counts(docs, norm: Normalizer = normalise) -> tuple[int, int]:
    accepted = [d for d in docs if _accepted(d)]
    wrong = sum(
        not all(field_outcomes(d["labels"], d["predicted"], norm).values()) for d in accepted
    )
    return wrong, len(accepted)


def silent_error_rate(docs, norm: Normalizer = normalise):
    return ratio(*silent_error_counts(docs, norm))


def automation_rate(docs):
    return ratio(sum(_accepted(d) for d in docs), len(docs))


def unnecessary_review_rate(docs, norm: Normalizer = normalise):
    """Correct, issue-free documents that were not auto-accepted."""
    clean = [
        d
        for d in docs
        if d.get("expected_decision") == "AUTO_ACCEPT"
        and not d.get("planted_issues")
        and all(field_outcomes(d["labels"], d["predicted"], norm).values())
    ]
    return ratio(sum(not _accepted(d) for d in clean), len(clean))


def precision_recall(found: set, planted: set):
    """Precision and recall for issue identifiers; empty denominators are ``n/a``."""
    hit = len(found & planted)
    return ratio(hit, len(found)), ratio(hit, len(planted))


def ece(pairs, bins=10):
    """pairs: (p_correct, correct). Equal-width bins."""
    if not pairs:
        return NA
    buckets = [[] for _ in range(bins)]
    for p, ok in pairs:
        buckets[min(int(p * bins), bins - 1)].append((p, ok))
    return sum(
        abs(sum(p for p, _ in b) - sum(ok for _, ok in b)) for b in buckets if b
    ) / len(pairs)


def brier(pairs):
    return ratio(sum((p - ok) ** 2 for p, ok in pairs), len(pairs))


def risk_coverage(pairs):
    """[(coverage, error rate)], accepting highest confidence first. Ties enter together."""
    if not pairs:
        return []
    ordered = sorted(pairs, key=lambda x: -x[0])
    curve, errors = [], 0
    for i, (p, ok) in enumerate(ordered, 1):
        errors += not ok
        if i == len(ordered) or ordered[i][0] != p:
            curve.append((i / len(ordered), errors / i))
    return curve


def latency(seconds_per_page):
    if not seconds_per_page:
        return {"median": NA, "p95": NA}
    ordered = sorted(seconds_per_page)
    return {
        "median": statistics.median(ordered),
        "p95": ordered[math.ceil(0.95 * len(ordered)) - 1],
    }


def bootstrap_ci(docs, metric, n=1000, seed=0, level=0.95):
    """Percentile interval, resampling whole document groups."""
    groups = {}
    for doc in docs:
        groups.setdefault(doc["group_id"], []).append(doc)
    keys = sorted(groups)
    if not keys:
        return NA
    rng = random.Random(seed)
    values = []
    for _ in range(n):
        sample = [d for k in rng.choices(keys, k=len(keys)) for d in groups[k]]
        value = metric(sample)
        if value != NA:
            values.append(value)
    if not values:
        return NA
    values.sort()
    tail = (1 - level) / 2
    return (values[int(tail * (len(values) - 1))], values[math.ceil((1 - tail) * (len(values) - 1))])
