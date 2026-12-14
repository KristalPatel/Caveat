from tools.check_locked_set import WORD, offenders


def test_flags_forbidden_reference(tmp_path):
    (tmp_path / "a.py").write_text(f"x = 'data/{WORD}'", encoding="utf-8")
    assert offenders(tmp_path) == ["a.py"]


def test_allows_final_eval(tmp_path):
    (tmp_path / "bench").mkdir()
    (tmp_path / "bench" / "final_eval.py").write_text(WORD, encoding="utf-8")
    assert offenders(tmp_path) == []
