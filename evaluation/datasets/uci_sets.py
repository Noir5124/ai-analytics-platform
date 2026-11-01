"""Datasets served by the UCI Machine Learning Repository (official zip files, cached under <cache>/uci/<id>/)."""
import io
import zipfile
from pathlib import Path

import pandas as pd

from evaluation.datasets._download import cached_zip
from evaluation.spec import DatasetSpec

UCI_BASE = "https://archive.ics.uci.edu/static/public"
URLS = {
    275: f"{UCI_BASE}/275/bike+sharing+dataset.zip",
    352: f"{UCI_BASE}/352/online+retail.zip",
    296: f"{UCI_BASE}/296/diabetes+130-us+hospitals+for+years+1999-2008.zip",
    222: f"{UCI_BASE}/222/bank+marketing.zip",
}


def _zip(cache: Path, uci_id: int) -> zipfile.ZipFile:
    return cached_zip(URLS[uci_id], cache / "uci" / str(uci_id) / "dataset.zip")


def _bike(cache: Path) -> pd.DataFrame:
    df = pd.read_csv(_zip(cache, 275).open("hour.csv"))
    # casual + registered = cnt, a sum the target is made of: removed so the demand model is not a trivial sum
    return df.drop(columns=["instant", "casual", "registered"])


def _online_retail(cache: Path) -> pd.DataFrame:
    csv = cache / "uci" / "352" / "online_retail.csv"
    if not csv.exists():  # reading the 24 MB workbook is slow: do it once and always load from the csv
        book = _zip(cache, 352).open("Online Retail.xlsx").read()
        pd.read_excel(io.BytesIO(book)).to_csv(csv, index=False)
    return pd.read_csv(csv)


def _hospital(cache: Path) -> pd.DataFrame:
    df = pd.read_csv(_zip(cache, 296).open("diabetic_data.csv"), dtype={"diag_1": str, "diag_2": str, "diag_3": str})
    df["readmitted"] = (df["readmitted"] == "<30").astype(int)  # readmitted within 30 days vs not
    return df


def _bank(cache: Path) -> pd.DataFrame:
    inner = zipfile.ZipFile(io.BytesIO(_zip(cache, 222).read("bank.zip")))
    return pd.read_csv(inner.open("bank-full.csv"), sep=";")


SPECS = [
    DatasetSpec(
        key="bike_sharing", title="Bike sharing, hourly demand", source="uci", source_id="275", licence="CC BY 4.0",
        niches=["delivery_logistics"], target="cnt", task="regression", loader=_bike, time_column="dteday",
        traits=("date", "numeric", "categorical_heavy"),
        why="Hourly demand over two years with weather and calendar inputs; a time axis.", references=("lightgbm", "autogluon")),
    DatasetSpec(
        key="online_retail", title="Online retail transactions", source="uci", source_id="352", licence="CC BY 4.0",
        niches=["sales_retail"], target="Quantity", task="regression", loader=_online_retail,
        time_column="InvoiceDate", group_column="CustomerID", traits=("date", "entities", "messy", "skewed"),
        why="Messy line items: returns, blanks and missing customer ids; repeated customers.",
        expect={"note": "Quantity x UnitPrice is avoided by predicting Quantity"}),
    DatasetSpec(
        key="hospital_readmission", title="Diabetes 130-US hospitals, 30-day readmission", source="uci",
        source_id="296", licence="CC BY 4.0", niches=["healthcare_ops"], target="readmitted",
        task="classification", loader=_hospital, group_column="patient_nbr",
        traits=("entities", "categorical_heavy", "messy", "imbalanced"),
        why="Repeated patients and '?' for missing values; imbalanced readmission flag."),
    DatasetSpec(
        key="bank_marketing", title="Bank marketing (term deposit)", source="uci", source_id="222",
        licence="CC BY 4.0", niches=["marketing"], target="y", task="classification", loader=_bank,
        traits=("imbalanced", "categorical_heavy", "leak_trap"),
        why="Campaign outcome; `duration` is only known after the call, a leak the guard cannot see.",
        expect={"leak_trap": "duration", "kind": "undetectable by design"}),
]
