"""Download every dataset (or the keys given), print a verification line for each and update datasets.lock.json.
Usage: python -m evaluation.datasets.lock [key ...]"""
import json
import sys
from pathlib import Path

import pandas as pd

from evaluation.datasets import DEFAULT_CACHE, LOCK_PATH, REGISTRY, frame_digest, load_lock, load_raw


def verify(key: str, cache: Path = DEFAULT_CACHE) -> tuple[dict, str]:
    spec = REGISTRY[key]
    df = load_raw(key, cache)
    parts = [f"{len(df)} rows x {df.shape[1]} cols", f"target {spec.target}"]
    y = df[spec.target]
    parts.append(f"{y.nunique()} classes {y.value_counts(normalize=True).round(3).to_dict()}" if spec.task == "classification"
                 else f"mean {y.mean():.3g} skew {y.skew():.2f} missing {y.isna().mean():.3f}")
    if spec.time_column:
        parts.append(f"{spec.time_column} parses {pd.to_datetime(df[spec.time_column], errors='coerce', format='mixed').notna().mean():.3f}")
    if spec.group_column:
        g = df[spec.group_column]
        parts.append(f"{spec.group_column}: {g.nunique()} distinct, {g.isna().mean():.3f} missing")
    return frame_digest(df), "; ".join(parts)


def main(keys: list[str]) -> int:
    lock = load_lock()
    failed = 0
    for key in keys or list(REGISTRY):
        try:
            lock[key], line = verify(key)
            print(f"OK   {key}: {line}", flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {key}: {type(exc).__name__}: {exc}", flush=True)
    LOCK_PATH.write_text(json.dumps(dict(sorted(lock.items())), indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
