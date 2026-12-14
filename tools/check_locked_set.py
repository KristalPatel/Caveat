"""Fail if code other than the allowed files refers to the locked test set."""

import sys
from pathlib import Path

WORD = "test_" + "locked"
ALLOWED = {
    "bench/final_eval.py",
    "data/generator/make_test.py",  # agree this name with Person A
}
SKIP_DIRS = {".git", ".venv", "venv", "build", "dist"}


def offenders(root: Path) -> list[str]:
    found = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root)
        if SKIP_DIRS.intersection(rel.parts) or rel.as_posix() in ALLOWED:
            continue
        if WORD in path.read_text(encoding="utf-8", errors="ignore"):
            found.append(rel.as_posix())
    return sorted(found)


def main() -> int:
    bad = offenders(Path(__file__).resolve().parents[1])
    for name in bad:
        print(f"{name} refers to {WORD}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
