import uuid

import numpy as np
import pandas as pd

from app.datasets.reader import read_dataframe
from app.pipeline.clean import clean_dataframe, impute_counts
from app.pipeline.profile import profile_dataframe
from app.pipeline.stages import StageContext
from tests.conftest import sample_path


def prepared(df, niches, target, raw=True):
    """(cleaned frame, StageContext) as the executor would hand them to the prediction stage."""
    columns = profile_dataframe(df, niches)["columns"]
    cleaned, actions = clean_dataframe(df, columns)
    ctx = StageContext(columns=columns, niches=niches, run_id=uuid.uuid4(), raw_df=df if raw else None,
                       impute_counts=impute_counts(actions), options={"prediction": {"target": target}})
    return cleaned, ctx


def sample(name, niches, target):
    raw = read_dataframe(sample_path(name).read_bytes(), "csv")
    return prepared(raw, niches, target)


def synthetic(n=600, seed=0, extra=None):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "a": rng.normal(size=n), "b": rng.normal(size=n), "grp": rng.choice(["x", "y", "z"], n),
        "when": pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 300, n), unit="D"),
    })
    return df.assign(**(extra or {}))
