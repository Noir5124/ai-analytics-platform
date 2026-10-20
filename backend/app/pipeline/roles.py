import pandas as pd

from app.niches.roles import ROLES, RoleSpec
from app.pipeline.parsing import normalize_name, parse_numeric

ROLE_THRESHOLD = 0.6
_MIN_FRAGMENT_LEN = 3  # a column name only "is contained in" a synonym if it is this long
_FORWARD_SCORE = 0.7  # synonym tokens appear inside the column name
_REVERSE_SCORE = 0.45  # column name is merely a fragment of a synonym: a weak hint, never confident alone


def _contains_tokens(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def _name_score(column: str, synonyms: list[str]) -> float:
    tokens = column.split("_")
    best = 0.0
    for syn in synonyms:
        if column == syn:
            return 0.9
        syn_tokens = syn.split("_")
        if _contains_tokens(tokens, syn_tokens):
            best = max(best, _FORWARD_SCORE)
        elif len(column) >= _MIN_FRAGMENT_LEN and _contains_tokens(syn_tokens, tokens):
            best = max(best, _REVERSE_SCORE)
    return best


def _plausibility(series: pd.Series, spec: RoleSpec) -> float:
    if spec.non_negative and (parse_numeric(series) < 0).any():
        return -0.3
    if spec.value_range is not None:
        lo, hi = spec.value_range
        values = parse_numeric(series).dropna()
        if ((values < lo) | (values > hi)).any():
            return -0.3
    return 0.1


def detect_roles(
    df: pd.DataFrame, types: dict[str, str], synonyms: dict[str, list[str]]
) -> dict[str, dict]:
    columns = list(df.columns)
    normalized_synonyms = {
        role: [normalize_name(s) for s in names] for role, names in synonyms.items() if role in ROLES
    }

    # candidates: (confidence, column index, role index, role)
    candidates: list[tuple[float, int, int, str]] = []
    for ci, column in enumerate(columns):
        name = normalize_name(column)
        for ri, (role, names) in enumerate(normalized_synonyms.items()):
            spec = ROLES[role]
            if types.get(column) != spec.expected_type:
                continue
            score = _name_score(name, names)
            if score == 0:
                continue
            confidence = min(1.0, round(score + _plausibility(df[column], spec), 2))
            candidates.append((confidence, ci, ri, role))

    result = {c: {"role": None, "confidence": 0.0} for c in columns}
    for confidence, ci, _, _ in candidates:
        column = columns[ci]
        result[column]["confidence"] = max(result[column]["confidence"], confidence)

    # Highest confidence first; ties go to the leftmost column. A column is used once, and so is a role
    # unless it is multi (then every confident column gets it).
    taken_roles: set[str] = set()
    taken_columns: set[int] = set()
    for confidence, ci, _, role in sorted(candidates, key=lambda c: (-c[0], c[1], c[2])):
        if ci in taken_columns or (role in taken_roles and not ROLES[role].multi):
            continue
        taken_roles.add(role)
        taken_columns.add(ci)
        if confidence >= ROLE_THRESHOLD:
            result[columns[ci]]["role"] = role
    return result
