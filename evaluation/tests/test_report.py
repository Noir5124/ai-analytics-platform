import json

from evaluation.report import write_run


def test_write_run_writes_json_without_nan_and_a_markdown_table(tmp_path):
    ok = {"key": "a", "status": "ok", "task": "regression", "rows_used": 400, "sampled": True, "validation_kind": "kfold",
          "best_model": "linear", "score_mean": 0.5, "score_std": 0.02, "baseline_mean": 0.0, "gain": 0.5,
          "weak_model": False, "suspiciously_good": False, "seconds": 3.0,
          "outer": {"gain": float("nan"), "coverage": 0.9}}
    bad = {"key": "b", "status": "error", "reason": "ValueError: ..."}
    write_run([ok, bad], "t", tmp_path, specs={})
    data = json.loads((tmp_path / "t.json").read_text())
    assert data[0]["outer"]["gain"] is None and [r["key"] for r in data] == ["a", "b"]
    md = (tmp_path / "t.md").read_text()
    assert "| Dataset | Niche |" in md and "error: ValueError" in md and "1 ok, 0 skipped, 1 error" in md
