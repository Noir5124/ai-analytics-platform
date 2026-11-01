"""Datasets served by OpenML (through scikit-learn's fetch_openml, so no extra dependency)."""
from pathlib import Path

import pandas as pd
from sklearn.datasets import fetch_openml

from evaluation.datasets._download import RETRIES, as_upload
from evaluation.spec import DatasetSpec


def _openml(data_id: int):
    def load(cache: Path) -> pd.DataFrame:
        last: Exception | None = None
        for _ in range(RETRIES):
            try:
                bunch = fetch_openml(data_id=data_id, as_frame=True, data_home=str(cache / "openml"), parser="auto")
                return as_upload(bunch.frame)
            except Exception as exc:  # noqa: BLE001 - network hiccups; the last error is reported
                last = exc
        raise RuntimeError(f"OpenML {data_id} failed to load ({type(last).__name__})")

    return load


def _nyc_taxi(cache: Path) -> pd.DataFrame:
    df = _openml(42208)(cache)
    for name in ("lpep_pickup_datetime", "lpep_dropoff_datetime"):  # the ARFF file wraps these values in quote marks
        df[name] = df[name].astype(str).str.strip("'")
    return df


SPECS = [
    DatasetSpec(
        key="nyc_taxi", title="NYC green taxi trips, December 2016", source="openml", source_id="42208",
        licence="Public (NYC TLC open data, as listed on OpenML)", niches=["delivery_logistics"],
        target="total_amount", task="regression", loader=_nyc_taxi, time_column="lpep_pickup_datetime",
        traits=("date", "leak_trap", "skewed"),
        why="Large real trip log with a time axis; the total is partly a sum of other columns.",
        expect={"leak_trap": "tip_amount, tolls_amount, extra, mta_tax, improvement_surcharge",
                "kind": "partial sum of columns (the fare is not in the file)"}),
    DatasetSpec(
        key="house_sales", title="King County house sales", source="openml", source_id="42092", licence="CC0",
        niches=["sales_retail"], target="price", task="regression", loader=_openml(42092), time_column="date",
        traits=("date", "numeric", "skewed"), why="Sales with a sale date and a skewed price target."),
    DatasetSpec(
        key="diamonds", title="Diamonds (ggplot2)", source="openml", source_id="42225", licence="Public domain",
        niches=["sales_retail"], target="price", task="regression", loader=_openml(42225),
        traits=("categorical_heavy", "skewed"), why="Product prices from categorical grades and physical measures."),
    DatasetSpec(
        key="adult", title="Adult census income", source="openml", source_id="1590", licence="CC BY 4.0",
        niches=["hr_employee"], target="class", task="classification", loader=_openml(1590),
        traits=("categorical_heavy",), why="Workforce demographics predicting an income band, the HR stand-in."),
    DatasetSpec(
        key="hr_attrition", title="IBM HR employee attrition", source="openml", source_id="43893",
        licence="ODbL + DbCL", niches=["hr_employee"], target="Attrition", task="classification",
        loader=_openml(43893), traits=("small", "imbalanced"),
        why="Small, imbalanced employee data where the honest answer may be a weak model.",
        expect={"signal": "weak to moderate"}),
    DatasetSpec(
        key="credit_default", title="Default of credit card clients", source="openml", source_id="42477",
        licence="CC0 (as listed on OpenML; UCI lists CC BY 4.0)", niches=["finance"], target="y",
        task="classification", loader=_openml(42477), traits=("imbalanced", "numeric"),
        why="Numeric, imbalanced default prediction with uninformative column names (x1..x23)."),
    DatasetSpec(
        key="german_credit", title="German credit (credit-g)", source="openml", source_id="31", licence="CC BY 4.0",
        niches=["finance"], target="class", task="classification", loader=_openml(31),
        traits=("small", "categorical_heavy"), why="Classic 1,000-row credit risk set; tests small-data behaviour.", references=("lightgbm", "autogluon")),

    DatasetSpec(
        key="telco_churn", title="Telco customer churn", source="openml", source_id="42178", licence="Public",
        niches=["marketing"], target="Churn", task="classification", loader=_openml(42178),
        traits=("messy", "imbalanced"), why="Customer churn with some blank charges and an imbalanced target.", references=("lightgbm", "autogluon")),

]
