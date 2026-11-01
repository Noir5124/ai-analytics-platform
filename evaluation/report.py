"""Write a harness run as JSON (machine) and markdown (people). Aggregates and column names only, never rows."""
import json
import math
import statistics
from pathlib import Path


def _clean(value):
    """JSON-safe: NaN and infinity become null, numpy scalars become Python numbers."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def load_run(path: Path | str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _num(value, spec=".3f") -> str:
    return "-" if value is None else format(value, spec)


def _niche(key: str, specs) -> str:
    spec = (specs or {}).get(key)
    return spec.niches[0] if spec else "-"


def _row(r: dict, specs) -> str:
    if r.get("status") != "ok":
        return f"| {r['key']} | {_niche(r['key'], specs)} | - | - | - | - | {r['status']}: {r.get('reason') or ''} | - | - | - | - | - | - |"
    outer = r.get("outer") or {}
    flags = ", ".join(n for n, on in (("weak", r.get("weak_model")), ("suspicious", r.get("suspiciously_good")),
                                       ("imbalanced", r.get("imbalanced")), ("skewed", r.get("skewed_target"))) if on)
    return (f"| {r['key']} | {_niche(r['key'], specs)} | {r['task']} | {r['rows_used']}{'*' if r.get('sampled') else ''} | "
            f"{r['validation_kind']} | {r['best_model']} | {_num(r['score_mean'])} ± {_num(r['score_std'])} | "
            f"{_num(r['baseline_mean'])} | {_num(r['gain'])} | {_num(outer.get('gain'))} | "
            f"{_num(outer.get('coverage'), '.2f')} | {flags or '-'} | {_num(r['seconds'], '.1f')} |")


def render_markdown(records: list[dict], tag: str, specs=None) -> str:
    head = ("| Dataset | Niche | Task | Rows | Validation | Best model | Score ± std | Baseline | Gain | Outer gain | "
            "Coverage (outer) | Flags | Seconds |")
    lines = [f"# Run {tag}", "", head, "|" + "---|" * 13, *[_row(r, specs) for r in records], ""]
    ok = [r for r in records if r.get("status") == "ok"]
    med = lambda xs: statistics.median(xs) if xs else None  # noqa: E731
    counts = {s: sum(r.get("status") == s for r in records) for s in ("ok", "skipped", "error", "timeout")}
    lines += [f"Median gain: CV {_num(med([r['gain'] for r in ok]))}, outer "
              f"{_num(med([r['outer']['gain'] for r in ok if r.get('outer', {}).get('gain') is not None]))}. "
              f"Datasets: {counts['ok']} ok, {counts['skipped']} skipped, {counts['error']} error, "
              f"{counts['timeout']} timeout. `*` = sampled rows.", ""]
    return "\n".join(lines)


def write_run(records: list[dict], tag: str, out_dir: Path | str, specs=None) -> None:
    """Writes `<tag>.json` (a list of records, sorted keys) and `<tag>.md`. `specs` (key -> DatasetSpec) supplies the
    niche column; by default the dataset registry is used when it can be imported."""
    if specs is None:
        try:
            from evaluation.datasets import REGISTRY as specs
        except ImportError:
            specs = None
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{tag}.json").write_text(json.dumps(_clean(records), indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    (out / f"{tag}.md").write_text(render_markdown(records, tag, specs), encoding="utf-8")
