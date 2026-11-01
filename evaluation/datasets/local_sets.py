"""Datasets that need no download: the repo's synthetic supply-chain file and two scikit-learn benchmarks."""
from pathlib import Path

import pandas as pd
from sklearn.datasets import fetch_california_housing, load_breast_cancer

from evaluation.datasets._download import RETRIES
from evaluation.spec import DatasetSpec

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPLY_CHAIN_FILE = "test-data/supply_chain_orders.csv"


def _supply_chain(cache: Path) -> pd.DataFrame:
    return pd.read_csv(REPO_ROOT / SUPPLY_CHAIN_FILE)


def _california(cache: Path) -> pd.DataFrame:
    last: Exception | None = None
    for _ in range(RETRIES):
        try:
            return fetch_california_housing(as_frame=True, data_home=str(cache / "sklearn")).frame
        except Exception as exc:  # noqa: BLE001 - network hiccups; the last error is reported
            last = exc
    raise RuntimeError(f"California housing failed to load ({type(last).__name__})")


def _breast_cancer(cache: Path) -> pd.DataFrame:
    return load_breast_cancer(as_frame=True).frame


SUPPLY_TRAITS = ("messy", "date", "imbalanced", "skewed")

SPECS = [
    DatasetSpec(
        key="supply_chain_cost", title="Supply chain orders: shipping cost", source="repo",
        source_id=SUPPLY_CHAIN_FILE, licence="Synthetic, generated in this repository",
        niches=["supply_chain", "sales_retail"], target="shipping_cost", task="regression", loader=_supply_chain,
        time_column="order_date", traits=SUPPLY_TRAITS, why="The project's own messy supply-chain orders file."),
    DatasetSpec(
        key="supply_chain_late", title="Supply chain orders: late delivery", source="repo",
        source_id=SUPPLY_CHAIN_FILE, licence="Synthetic, generated in this repository",
        niches=["supply_chain", "sales_retail"], target="late_delivery", task="classification",
        loader=_supply_chain, time_column="order_date", traits=SUPPLY_TRAITS,
        why="Same file, imbalanced late-delivery flag."),
    DatasetSpec(
        key="california_housing", title="California housing", source="sklearn", source_id="fetch_california_housing",
        licence="Public domain (StatLib, Pace and Barry 1997)", niches=["sales_retail"], target="MedHouseVal",
        task="regression", loader=_california, traits=("numeric",), why="Standard regression benchmark.",
        references=("lightgbm", "autogluon")),
    DatasetSpec(
        key="breast_cancer", title="Breast cancer Wisconsin (diagnostic)", source="sklearn",
        source_id="load_breast_cancer", licence="CC BY 4.0 (UCI WDBC)", niches=["healthcare_ops"], target="target",
        task="classification", loader=_breast_cancer, traits=("small", "numeric"),
        why="Standard small classification benchmark."),
]
