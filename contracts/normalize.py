"""Shared normalisation (both approve changes). Parsers, matching and metrics all use this."""
import re
from datetime import datetime
from typing import Optional

_WS = re.compile(r"\s+")


def norm_text(s: Optional[str]) -> Optional[str]:
    """Trim and collapse spaces. Case is kept; use cmp_key for comparison."""
    if s is None:
        return None
    s = _WS.sub(" ", s).strip()
    return s or None


def cmp_key(s: Optional[str]) -> Optional[str]:
    """Casefolded key for comparison only. Never store this."""
    s = norm_text(s)
    return s.casefold() if s is not None else None


_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d")


def norm_date(s: Optional[str]) -> Optional[str]:
    """Day-first input -> ISO YYYY-MM-DD. None if unparseable (never guess)."""
    s = norm_text(s)
    if s is None:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def norm_number(s: Optional[str]) -> Optional[str]:
    """Plain decimal string. '1,234.50' -> '1234.5'. None if not a clean number.
    Does NOT convert O->0 / I->1 / S->5 (contract rule 4)."""
    s = norm_text(s)
    if s is None:
        return None
    s = s.replace(",", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"
