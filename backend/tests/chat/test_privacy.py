import json

from app.chat.privacy import cap, strip_private


def _payload():
    return {
        "charts": [
            {"id": "scatter", "type": "scatter", "contains_points": True, "data": [{"x": 1, "y": 2}], "title": "s"},
            {"id": "bars", "type": "hbar", "data": [{"label": "a", "value": 1}]},
        ],
        "holdout_points": [{"actual": 1, "predicted": 2}],
        "nested": {"deeper": [{"points": [1, 2, 3], "learning_curve": {"sizes": [1]}, "keep": 1}]},
        "contains_points": True,
    }


def test_strips_points_any_depth():
    out = strip_private(_payload())
    assert "data" not in out["charts"][0] and out["charts"][0]["title"] == "s"
    assert out["charts"][1]["data"] == [{"label": "a", "value": 1}]
    text = json.dumps(out)
    for key in ("holdout_points", "points", "learning_curve"):
        assert f'"{key}"' not in text
    assert out["nested"]["deeper"][0] == {"keep": 1}


def test_strip_does_not_mutate_input():
    original = _payload()
    strip_private(original)
    assert "holdout_points" in original and "data" in original["charts"][0]


def test_cap_truncates_to_limit():
    groups = [{"label": f"group {i}", "value": i * 1.5} for i in range(500)]
    out = cap({"cite": "kpi:x", "groups": groups})
    assert len(json.dumps(out)) <= 12000
    assert out["truncated"] is True and out["cite"] == "kpi:x"
    assert 0 < len(out["groups"]) < 500


def test_cap_leaves_small_results_untouched():
    small = {"groups": [{"label": "a", "value": 1}]}
    assert cap(small) is small and "truncated" not in small


def test_cap_cuts_the_longest_list_first():
    out = cap({"short": [1, 2, 3], "long": list(range(5000))}, limit=2000)
    assert out["short"] == [1, 2, 3] and len(out["long"]) < 5000


def test_cap_handles_one_huge_string():
    out = cap({"note": "x" * 50_000})
    assert len(json.dumps(out)) <= 12000 and out["truncated"] is True
