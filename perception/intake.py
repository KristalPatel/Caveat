"""Stage 0: intake + quality gate (A). Checks the real file header, never the extension."""
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 3

_MAGIC = {
    b"%PDF-": "pdf",
    b"\x89PNG\r\n\x1a\n": "png",
    b"\xff\xd8\xff": "jpg",
}


@dataclass(frozen=True)
class Intake:
    ok: bool
    doc_id: str = ""
    kind: Optional[str] = None
    error: Optional[str] = None


def sniff_kind(head: bytes) -> Optional[str]:
    for magic, kind in _MAGIC.items():
        if head.startswith(magic):
            return kind
    return None


def doc_id_from_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def check_file(path: str | Path) -> Intake:
    p = Path(path)
    try:
        size = p.stat().st_size
    except OSError:
        return Intake(False, error="file not found or unreadable")
    if size == 0:
        return Intake(False, error="empty file")
    if size > MAX_BYTES:
        return Intake(False, error="file too large")
    data = p.read_bytes()
    kind = sniff_kind(data[:16])
    if kind is None:
        return Intake(False, doc_id=doc_id_from_bytes(data), error="unsupported or mismatched file type")
    if kind == "pdf" and b"/Encrypt" in data[-4096:] + data[:4096]:
        return Intake(False, doc_id=doc_id_from_bytes(data), kind=kind, error="password-protected PDF")
    return Intake(True, doc_id=doc_id_from_bytes(data), kind=kind)
