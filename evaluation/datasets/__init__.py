"""Dataset registry, loading, sampling and the drift lock.

`REGISTRY` maps a dataset key to its `DatasetSpec`. `load_dataset` returns the raw frame (never cleaned) after
sampling to the spec's row cap; the size before sampling is left in `df.attrs`. `datasets.lock.json` holds a hash of
each raw frame so a changed download is noticed (a warning in the harness, a failing check in the tests)."""
import hashlib
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from evaluation.spec import DatasetSpec

SAMPLE_SEED = 42
DEFAULT_CACHE = Path("evaluation/.cache")
LOCK_PATH = Path(__file__).resolve().parent.parent / "datasets.lock.json"


def sample_rows(df: pd.DataFrame, spec: DatasetSpec, max_rows: int, seed: int = SAMPLE_SEED) -> tuple[pd.DataFrame, bool]:
    """(frame, was_sampled). Seeded; original row order and index labels kept. A spec with a group column keeps
    whole entities (entities are drawn in random order while they still fit under the cap; a row without an entity id
    counts as its own entity); otherwise rows are drawn uniformly."""
    if len(df) <= max_rows:
        return df, False
    rng = np.random.default_rng(seed)
    if spec.group_column and spec.group_column in df.columns:
        raw_ids = df[spec.group_column]
        ids = raw_ids.astype(object).where(raw_ids.notna(), pd.Series([f"__missing_{i}" for i in range(len(df))], index=df.index))
        codes = pd.Series(pd.factorize(ids.astype(str))[0], index=df.index)
        sizes = codes.value_counts()
        kept, total = [], 0
        for g in rng.permutation(sizes.index.to_numpy()):
            if total + sizes[g] > max_rows:
                continue
            kept.append(g)
            total += int(sizes[g])
            if total >= max_rows:
                break
        return df[codes.isin(kept)], True
    take = np.sort(rng.choice(len(df), size=max_rows, replace=False))
    return df.iloc[take], True


def _registry() -> dict[str, DatasetSpec]:
    from evaluation.datasets import local_sets, openml_sets, uci_sets

    order = ["bike_sharing", "nyc_taxi", "house_sales", "diamonds", "online_retail", "supply_chain_cost",
             "supply_chain_late", "adult", "hr_attrition", "credit_default", "german_credit", "bank_marketing",
             "telco_churn", "hospital_readmission", "california_housing", "breast_cancer"]
    found = {s.key: s for s in [*openml_sets.SPECS, *uci_sets.SPECS, *local_sets.SPECS]}
    return {key: found[key] for key in order}


REGISTRY: dict[str, DatasetSpec] = _registry()


def frame_digest(df: pd.DataFrame) -> dict:
    """What the lock stores for a raw frame: hash of its CSV bytes plus its shape."""
    return {"sha256": hashlib.sha256(df.to_csv(index=False).encode("utf-8")).hexdigest(),
            "rows": int(len(df)), "cols": int(df.shape[1])}


def load_lock(path: Path = LOCK_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def lock_mismatch(key: str, df: pd.DataFrame, lock: dict | None = None) -> str | None:
    """A message when the raw frame differs from the locked one (or is not locked yet), else None."""
    lock = load_lock() if lock is None else lock
    entry = lock.get(key)
    if entry is None:
        return f"{key}: not in datasets.lock.json"
    seen = frame_digest(df)
    if seen == entry:
        return None
    return (f"{key}: the downloaded data changed (locked {entry['rows']} rows x {entry['cols']} cols, "
            f"now {seen['rows']} x {seen['cols']}{', same shape but different values' if (seen['rows'], seen['cols']) == (entry['rows'], entry['cols']) else ''})")


def load_raw(key: str, cache_dir: Path = DEFAULT_CACHE) -> pd.DataFrame:
    """The full raw frame from the loader (downloaded into `cache_dir` the first time)."""
    spec = REGISTRY[key]
    df = spec.loader(Path(cache_dir))
    if spec.target not in df.columns:
        raise KeyError(f"{key}: target column {spec.target!r} is not in the loaded data")
    return df


def load_dataset(key: str, cache_dir: Path = DEFAULT_CACHE, *, check_lock: bool = True) -> pd.DataFrame:
    """Raw frame, sampled to the spec's `max_rows` (`df.attrs["rows_loaded"]` / `["sampled"]` record the original size).
    A drifted download only warns: the run continues and the record shows the data it really used."""
    spec = REGISTRY[key]
    df = load_raw(key, cache_dir)
    if check_lock:
        message = lock_mismatch(key, df)
        if message:
            warnings.warn(message, stacklevel=2)
    rows_loaded = len(df)
    df, sampled = sample_rows(df, spec, spec.max_rows)
    df.attrs["rows_loaded"], df.attrs["sampled"] = int(rows_loaded), bool(sampled)
    return df
