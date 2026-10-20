import pandas as pd

from app.pipeline.stages import StageResult
from tests.datasets.test_datasets_api import auth_headers, upload
from tests.conftest import sample_path


def make_dataset(client, email="a@x.com"):
    h = auth_headers(client, email)
    r = upload(client, h, sample_path("sales_retail.csv"), "sales_retail")
    assert r.status_code == 201
    return h, r.json()["id"]


def ok_stage(name):
    def stage(df, ctx):
        return StageResult(payload={"stage": name, "rows": len(df)})
    return stage


def df_stage(df, ctx):
    return StageResult(payload={"rows": len(df)}, df=df.assign(cleaned_flag=True))


def boom_stage(df, ctx):
    raise ValueError(f"secret value {df.iloc[0, 0]}")
