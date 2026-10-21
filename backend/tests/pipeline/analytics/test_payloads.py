import json

import pandas as pd

from app.pipeline import stages
from app.pipeline.analytics.correlations import correlations_stage
from app.pipeline.analytics.distributions import distributions_stage
from app.pipeline.analytics.segments import segments_stage
from app.pipeline.analytics.top_bottom import top_bottom_stage
from app.pipeline.analytics.trends import trends_stage
from tests.pipeline.analytics.helpers import ctx, sales_frame

ALL = [distributions_stage, correlations_stage, segments_stage, trends_stage, top_bottom_stage]


def test_payloads_no_raw_values_except_flagged_scatter():
    df, columns = sales_frame(n=2000)
    for stage in ALL:
        payload = stage(df, ctx(columns)).payload
        assert "ORD-" not in json.dumps(payload)  # ids never leave
        for chart in payload["charts"]:
            if chart["type"] == "scatter":
                assert chart["contains_points"] is True and len(chart["data"]) <= 500
            else:
                assert "contains_points" not in chart and len(chart["data"]) <= 200  # aggregates, never row-level


def test_stages_registered_in_order():
    names = [(s[0], s[3]) for s in stages.PIPELINE]
    assert names[-6:] == [("kpis", "kpis"), ("distributions", "distributions"), ("correlations", "correlations"),
                          ("segments", "segments"), ("trends", "trends"), ("top_bottom", "top_bottom")]


def test_stages_do_not_mutate_input():
    df, columns = sales_frame()
    before = df.copy()
    for stage in ALL:
        stage(df, ctx(columns))
    pd.testing.assert_frame_equal(df, before)
