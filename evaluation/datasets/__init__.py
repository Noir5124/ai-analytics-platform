"""Dataset registry and loading (the registry itself is added by the dataset task; sampling lives here)."""
import numpy as np
import pandas as pd

from evaluation.spec import DatasetSpec

SAMPLE_SEED = 42


def sample_rows(df: pd.DataFrame, spec: DatasetSpec, max_rows: int, seed: int = SAMPLE_SEED) -> tuple[pd.DataFrame, bool]:
    """(frame, was_sampled). Seeded; original row order and index labels kept. A spec with a group column keeps
    whole entities (entities are drawn in random order while they still fit under the cap); otherwise rows are
    drawn uniformly."""
    if len(df) <= max_rows:
        return df, False
    rng = np.random.default_rng(seed)
    if spec.group_column and spec.group_column in df.columns:
        ids = df[spec.group_column].astype(object).where(df[spec.group_column].notna(), "__missing__").astype(str)
        codes = pd.Series(pd.factorize(ids)[0], index=df.index)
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
