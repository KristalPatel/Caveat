from contracts.normalize import norm_date, norm_number
from perception import process
from perception.intake import check_file


def test_empty_file_rejected(tmp_path):
    p = tmp_path / "a.png"; p.write_bytes(b"")
    assert not check_file(p).ok


def test_extension_lies(tmp_path):
    p = tmp_path / "a.png"; p.write_bytes(b"just text, not an image")
    r = check_file(p)
    assert not r.ok and "type" in r.error


def test_real_png_header_accepted(tmp_path):
    p = tmp_path / "a.txt"; p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
    r = check_file(p)
    assert r.ok and r.kind == "png" and len(r.doc_id) == 16


def test_same_file_same_id(tmp_path):
    a = tmp_path / "a.png"; b = tmp_path / "b.png"
    for p in (a, b): p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 20)
    assert check_file(a).doc_id == check_file(b).doc_id


def test_process_never_raises_on_missing_file():
    r = process("/nope/missing.png")
    assert r.status == "failed" and r.error


def test_normalizers():
    assert norm_date("15/01/2026") == "2026-01-15"
    assert norm_date("garbage") is None
    assert norm_number("1,234.50") == "1234.5"
    assert norm_number("O5") is None   # never silently O->0
