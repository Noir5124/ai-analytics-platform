"""Before/after comparison of two harness runs and the fixed acceptance rule (plan decision 5).

A change is accepted only if every rule holds; the verdict names each rule that failed. Thresholds are constants so
the rule never depends on a judgement call made after seeing the numbers."""
import json
import math
import statistics
import sys
from dataclasses import dataclass, field

OUTER_NOISE = 0.02
CV_NOISE_FLOOR = 0.01
LOSS_LIMIT = 0.03
COVERAGE_TARGET = 0.90
COVERAGE_SLACK = 0.01
COVERAGE_Z = 1.96
TOTAL_TIME_RATIO = 1.25
DATASET_TIME_RATIO = 1.5
FAST_DATASET_SECONDS = 20.0


@dataclass
class Verdict:
    accepted: bool
    reasons: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    medians: dict = field(default_factory=dict)


def coverage_tolerance(n_test: int) -> float:
    """How far a measured coverage may sit from the 90% target before it is more than chance: the 95% binomial
    interval for n test rows, plus one point of slack."""
    return COVERAGE_Z * math.sqrt(COVERAGE_TARGET * (1 - COVERAGE_TARGET) / n_test) + COVERAGE_SLACK


def _outer(rec: dict, name: str):
    return (rec.get("outer") or {}).get(name)


def _median(values: list[float]) -> float | None:
    return float(statistics.median(values)) if values else None


def _row(key: str, b: dict, a: dict) -> dict:
    row = {"key": key, "status": a.get("status"), "seconds_before": b.get("seconds"), "seconds_after": a.get("seconds"),
           "flags_before": _flags(b), "flags_after": _flags(a), "coverage_before": _outer(b, "coverage"),
           "coverage_after": _outer(a, "coverage"), "n_test_after": _outer(a, "n_test"), "cv_delta": None, "outer_delta": None, "cv_noise": None}
    if a.get("status") == "ok" and b.get("status") == "ok":
        row["cv_before"], row["cv_after"] = b.get("gain"), a.get("gain")
        row["outer_before"], row["outer_after"] = _outer(b, "gain"), _outer(a, "gain")
        if b.get("gain") is not None and a.get("gain") is not None:
            row["cv_delta"] = a["gain"] - b["gain"]
            row["cv_noise"] = max(b.get("score_std") or 0.0, a.get("score_std") or 0.0, CV_NOISE_FLOOR)
        if row["outer_before"] is not None and row["outer_after"] is not None:
            row["outer_delta"] = row["outer_after"] - row["outer_before"]
    return row


def _flags(rec: dict) -> list[str]:
    return [name for name, on in (("weak", rec.get("weak_model")), ("suspicious", rec.get("suspiciously_good"))) if on]


def compare(before: list[dict], after: list[dict], allowed_losses: set[str] | frozenset = frozenset()) -> Verdict:
    """`allowed_losses`: dataset keys whose loss beyond the limit is documented with a reason in experiments.md."""
    old, new = {r["key"]: r for r in before}, {r["key"]: r for r in after}
    reasons: list[str] = []
    rows = [_row(k, old[k], new[k]) for k in new if k in old]
    for k in old.keys() - new.keys():
        reasons.append(f"{k}: missing from the new run")
    for r in after:
        if r.get("status") in ("error", "timeout"):
            reasons.append(f"{r['key']}: {r['status']} ({r.get('reason')})")
        elif r.get("status") == "skipped" and old.get(r["key"], {}).get("status") == "ok":
            reasons.append(f"{r['key']}: error, was modelled before but is now skipped ({r.get('reason')})")
    ok = [r for r in rows if r["cv_delta"] is not None or r["outer_delta"] is not None]
    outer_d = [r["outer_delta"] for r in ok if r["outer_delta"] is not None]
    cv_d = [r["cv_delta"] for r in ok if r["cv_delta"] is not None]
    med_outer, med_cv = _median(outer_d), _median(cv_d)
    improved = sum(d > OUTER_NOISE for d in outer_d)
    worsened = sum(d < -OUTER_NOISE for d in outer_d)

    # (a) medians do not fall
    if med_outer is None:
        reasons.append("no dataset has an outer score in both runs")
    elif med_outer < 0:
        reasons.append(f"median outer gain fell by {-med_outer:.3f}")
    if med_cv is not None and med_cv < 0:
        reasons.append(f"median CV gain fell by {-med_cv:.3f}")
    # (b) more datasets improve than worsen, beyond noise
    if improved == 0 and worsened == 0:
        reasons.append(f"no change beyond noise (outer noise {OUTER_NOISE}): tied")
    elif improved <= worsened:
        reasons.append(f"improved {improved} datasets beyond noise but worsened {worsened}")
    # (c) no dataset loses more than the limit
    limit = max(OUTER_NOISE, LOSS_LIMIT)
    for r in ok:
        if r["outer_delta"] is not None and r["outer_delta"] < -limit and r["key"] not in allowed_losses:
            reasons.append(f"{r['key']}: outer gain worsened by {-r['outer_delta']:.3f} (limit {limit})")
    # (d) honesty invariants
    for r in ok:
        cov, n_test = r["coverage_after"], r["n_test_after"]
        if cov is not None and n_test:
            tolerance = coverage_tolerance(n_test)
            before_dev = abs(r["coverage_before"] - COVERAGE_TARGET) if r["coverage_before"] is not None else 0.0
            # a dataset that was already outside the interval before the change (e.g. a time shift) is only
            # rejected if the change made it worse: the baseline's own coverage never blocks an experiment
            if abs(cov - COVERAGE_TARGET) > max(tolerance, before_dev + COVERAGE_SLACK):
                reasons.append(f"{r['key']}: outer coverage {cov:.3f} is further than {tolerance:.3f} from "
                               f"{COVERAGE_TARGET} (95% binomial interval for {n_test} test rows)")
        b, a = old[r["key"]], new[r["key"]]
        if b.get("weak_model") and not a.get("weak_model") and not (r["outer_delta"] or 0) > OUTER_NOISE:
            reasons.append(f"{r['key']}: weak model flag flipped to false without an outer gain beyond noise")
        if a.get("suspiciously_good") and not b.get("suspiciously_good"):
            reasons.append(f"{r['key']}: new suspiciously good flag")
    # (e) time
    both = [r for r in ok if r["seconds_before"] and r["seconds_after"]]
    total_before, total_after = sum(r["seconds_before"] for r in both), sum(r["seconds_after"] for r in both)
    ratio = total_after / total_before if total_before else None
    if ratio is not None and ratio > TOTAL_TIME_RATIO:
        reasons.append(f"total time {ratio:.2f}x the accepted run (limit {TOTAL_TIME_RATIO}x)")
    for r in both:
        if r["seconds_after"] > DATASET_TIME_RATIO * r["seconds_before"] and r["seconds_after"] >= FAST_DATASET_SECONDS:
            reasons.append(f"{r['key']}: time {r['seconds_after']:.0f}s vs {r['seconds_before']:.0f}s "
                           f"(limit {DATASET_TIME_RATIO}x)")
    medians = {"outer": med_outer, "cv": med_cv, "improved": improved, "worsened": worsened,
               "tied": len(outer_d) - improved - worsened, "time_ratio": ratio}
    return Verdict(accepted=not reasons, reasons=reasons, rows=rows, medians=medians)


def _fmt(value, spec=".3f") -> str:
    return "-" if value is None else format(value, spec)


def _signed(value) -> str:
    return "-" if value is None else f"{value:+.3f}"


def render(verdict: Verdict) -> str:
    m = verdict.medians
    lines = [f"## Verdict: {'ACCEPTED' if verdict.accepted else 'REJECTED'}", ""]
    if verdict.reasons:
        lines += ["Failed rules:", *[f"- {r}" for r in verdict.reasons], ""]
    lines += [f"Median change in gain: outer {_signed(m.get('outer'))}, CV {_signed(m.get('cv'))}. "
              f"Beyond noise: {m.get('improved', 0)} improved, {m.get('worsened', 0)} worsened, {m.get('tied', 0)} tied. "
              f"Time ratio {_fmt(m.get('time_ratio'), '.2f')}.", "",
              "| Dataset | Status | CV gain before | CV gain after | CV change | Outer gain before | Outer gain after | "
              "Outer change | Seconds before | Seconds after | Flags before | Flags after |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in verdict.rows:
        lines.append(f"| {r['key']} | {r['status']} | {_fmt(r.get('cv_before'))} | {_fmt(r.get('cv_after'))} | "
                     f"{_signed(r['cv_delta'])} | {_fmt(r.get('outer_before'))} | {_fmt(r.get('outer_after'))} | "
                     f"{_signed(r['outer_delta'])} | {_fmt(r['seconds_before'], '.1f')} | {_fmt(r['seconds_after'], '.1f')} | "
                     f"{', '.join(r['flags_before']) or '-'} | {', '.join(r['flags_after']) or '-'} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m evaluation.compare BEFORE.json AFTER.json", file=sys.stderr)
        return 2
    runs = []
    for path in argv:
        with open(path, encoding="utf-8") as fh:
            runs.append(json.load(fh))
    verdict = compare(*runs)
    print(render(verdict))
    return 0 if verdict.accepted else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
