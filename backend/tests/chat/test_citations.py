from app.chat.citations import TAB_FOR, parse_citations

KNOWN = {"kpi:on_time_rate": "On-time rate", "run": "This run", "chart:sales_by_region": "Sales by region"}


def test_known_markers_become_chips_in_order_and_deduplicate():
    text = "On time is 90% [kpi:on_time_rate]. Regions differ [chart:sales_by_region] [kpi:on_time_rate] overall [run]."
    out, chips = parse_citations(text, KNOWN)
    assert [c["id"] for c in chips] == ["kpi:on_time_rate", "chart:sales_by_region", "run"]
    assert chips[0] == {"id": "kpi:on_time_rate", "label": "On-time rate", "tab": "kpis"}
    assert chips[2]["tab"] == "overview"
    assert out == "On time is 90%. Regions differ overall."


def test_unknown_markers_removed_and_not_listed():
    out, chips = parse_citations("Fine [kpi:nope] and [model:x] here [quality].", KNOWN)
    assert chips == [] and out == "Fine and here."


def test_no_leftover_brackets_or_double_spaces():
    out, _ = parse_citations(
        "[kpi:on_time_rate] Start  middle [run] [kpi:zzz] end (see [chart:sales_by_region])", KNOWN
    )
    assert "[" not in out and "]" not in out and "  " not in out
    assert out == "Start middle end (see)"


def test_tab_mapping():
    assert TAB_FOR["kpi"] == "kpis" and TAB_FOR["forecast"] == "predictions" and TAB_FOR["whatif"] == "whatif"
    _, chips = parse_citations("[kpi:on_time_rate]", KNOWN)
    assert chips[0]["tab"] == "kpis"
