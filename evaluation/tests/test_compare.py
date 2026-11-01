import pytest
import copy

from evaluation.compare import compare, render


def rec(key, cv=0.5, outer=0.5, std=0.01, cov=0.9, seconds=30.0, weak=False, suspicious=False, status="ok", n_test=3000):
    return {"key": key, "status": status, "gain": cv, "score_std": std, "seconds": seconds, "weak_model": weak,
            "suspiciously_good": suspicious, "task": "regression",
            "outer": {"gain": outer, "coverage": cov, "n_test": n_test}}


def base(n=6):
    return [rec(f"d{i}") for i in range(n)]


def bumped(records, outer=0.0, cv=0.0, only=None, **over):
    out = copy.deepcopy(records)
    for r in out:
        if only is None or r["key"] in only:
            r["outer"]["gain"] += outer
            r["gain"] += cv
            r.update(over)
    return out


def test_improvement_beyond_noise_is_accepted():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    v = compare(before, after)
    assert v.accepted, v.reasons
    assert v.medians["outer"] == pytest.approx(0.05) and v.medians["improved"] == 6


def test_gain_inside_noise_is_tied_and_rejected():
    before = base()
    after = bumped(before, outer=0.01, cv=0.005)
    v = compare(before, after)
    assert not v.accepted
    assert any("no change beyond noise" in r for r in v.reasons)


def test_one_dataset_losing_more_than_limit_rejects():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[0]["outer"]["gain"] = before[0]["outer"]["gain"] - 0.06
    v = compare(before, after)
    assert not v.accepted and any("d0" in r and "worsen" in r for r in v.reasons)
    assert compare(before, after, allowed_losses={"d0"}).accepted


def test_loss_within_limit_is_allowed():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[0]["outer"]["gain"] = before[0]["outer"]["gain"] - 0.025  # beyond noise (0.02) but under the 0.03 limit
    assert compare(before, after).accepted


def test_coverage_below_085_rejects():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[2]["outer"]["coverage"] = 0.80
    v = compare(before, after)
    assert not v.accepted and any("coverage" in r for r in v.reasons)


def test_coverage_check_is_binomial_in_the_number_of_test_rows():
    from evaluation.compare import coverage_tolerance

    assert coverage_tolerance(3000) < 0.022 and coverage_tolerance(200) > 0.05
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[1]["outer"]["coverage"] = 0.93  # 3 points off with 3,000 test rows is more than chance
    v = compare(before, after)
    assert not v.accepted and any("d1" in r and "binomial" in r for r in v.reasons)
    after[1]["outer"]["n_test"] = 200  # but with 200 rows it is ordinary noise
    assert compare(before, after).accepted
    after[1]["outer"]["coverage"] = 0.97  # a bigger miss is rejected whatever n is
    assert not compare(before, after).accepted


def test_coverage_already_outside_before_is_not_blamed_on_the_change():
    before = base()
    before[0]["outer"]["coverage"] = 0.86  # time-shifted dataset, off in the accepted run too
    after = bumped(before, outer=0.05, cv=0.05)
    assert compare(before, after).accepted
    after[0]["outer"]["coverage"] = 0.83  # but making it worse is rejected
    assert not compare(before, after).accepted


def test_coverage_inside_the_binomial_interval_is_accepted_even_if_it_fell():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[2]["outer"]["coverage"] = 0.885  # fell 1.5 points, still within tolerance for 3,000 rows
    assert compare(before, after).accepted


def test_new_weak_to_not_weak_flip_without_gain_rejects():
    before = bumped(base(), weak_model=True, only={"d0"})
    after = bumped(before, outer=0.05, cv=0.05)
    after[0]["weak_model"] = False
    after[0]["outer"]["gain"] = before[0]["outer"]["gain"] + 0.01  # inside noise
    v = compare(before, after)
    assert not v.accepted and any("weak" in r for r in v.reasons)
    after[0]["outer"]["gain"] = before[0]["outer"]["gain"] + 0.05  # a real gain justifies the flip
    assert compare(before, after).accepted


def test_new_suspiciously_good_rejects():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[3]["suspiciously_good"] = True
    assert not compare(before, after).accepted


def test_error_status_rejects():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05)
    after[4] = {"key": "d4", "status": "error", "reason": "ValueError"}
    v = compare(before, after)
    assert not v.accepted and any("d4" in r and "error" in r for r in v.reasons)


def test_time_over_budget_rejects():
    before = base()
    after = bumped(before, outer=0.05, cv=0.05, seconds=45.0)  # 1.5x each, total 1.5x
    v = compare(before, after)
    assert not v.accepted and any("time" in r for r in v.reasons)


def test_one_slow_dataset_rejects_unless_under_twenty_seconds():
    before = [rec("a", seconds=10.0), rec("b", seconds=100.0), rec("c", seconds=100.0), rec("d", seconds=100.0)]
    after = bumped(before, outer=0.05, cv=0.05)
    after[0]["seconds"] = 19.0  # 1.9x but under 20 s: fine
    assert compare(before, after).accepted
    after[0]["seconds"] = 25.0
    assert not compare(before, after).accepted


def test_render_names_every_failed_rule_and_dataset():
    before = base(3)
    after = bumped(before, outer=-0.05, cv=-0.05)
    text = render(compare(before, after))
    assert "REJECTED" in text and "d0" in text and "median" in text
