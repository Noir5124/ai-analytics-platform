from app.kpis.timeaxis import pick_time_column

MIN_ROWS_FOR_ML = 100


def compute_capabilities(columns: dict[str, dict], row_count: int) -> dict[str, bool]:
    """Which analysis features the dataset can support. `columns[c]` has type, role, unique_count."""
    infos = list(columns.values())

    def categorical_with(lo: int, hi: int) -> bool:
        return any(c["type"] == "categorical" and lo <= c["unique_count"] <= hi for c in infos)

    return {
        "has_time_axis": pick_time_column(columns) is not None,
        "has_measures": any(
            c["type"] == "numeric" and c.get("usage", "measure") in ("measure", "kpi_role") for c in infos),
        "has_datetime": any(c["type"] == "datetime" for c in infos),
        "has_numeric_target": any(c["type"] == "numeric" for c in infos),
        "has_categorical_target": categorical_with(2, 20),
        "has_segments": categorical_with(2, 50),
        "min_rows_for_ml": row_count >= MIN_ROWS_FOR_ML,
    }
