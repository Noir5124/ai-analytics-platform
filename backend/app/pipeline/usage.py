_TYPE_USAGE = {
    "numeric": "measure",
    "categorical": "dimension",
    "boolean": "flag",
    "datetime": "time",
}


def column_usage(type_: str, role: str | None) -> str:
    """How a column feeds analysis: a role makes it a KPI input, otherwise its type decides."""
    if role:
        return "kpi_role"
    return _TYPE_USAGE.get(type_, "excluded")
