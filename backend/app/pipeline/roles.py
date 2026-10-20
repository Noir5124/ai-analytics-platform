import pandas as pd

from app.niches.roles import ROLES, RoleSpec
from app.pipeline.parsing import normalize_name, parse_numeric

ROLE_THRESHOLD = 0.6
_MIN_FRAGMENT_LEN = 3  # a column name only "is contained in" a synonym if it is this long
_FORWARD_SCORE = 0.7  # synonym tokens appear inside the column name
_REVERSE_SCORE = 0.45  # column name is merely a fragment of a synonym: a weak hint, never confident alone
_EXACT_SCORE = 0.9  # whole column name equals a synonym
_ROLE_NAME_SCORE = 0.95  # whole column name equals the role id itself: beats any other exact synonym


def _contains_tokens(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def _name_score(column: str, synonyms: list[str], exact_only: frozenset[str] = frozenset()) -> tuple[float, int]:
    """(score, rank of the best synonym); a lower rank means the synonym is listed earlier in the role."""
    tokens = column.split("_")
    best, best_rank = 0.0, len(synonyms)
    for rank, syn in enumerate(synonyms):
        if column == syn:
            score = _EXACT_SCORE
        elif syn in exact_only:
            continue  # generic words ("amount", "rate", ...) only count when they are the whole column name
        else:
            syn_tokens = syn.split("_")
            if _contains_tokens(tokens, syn_tokens):
                score = _FORWARD_SCORE
            elif len(column) >= _MIN_FRAGMENT_LEN and _contains_tokens(syn_tokens, tokens):
                score = _REVERSE_SCORE
            else:
                continue
        if score > best:
            best, best_rank = score, rank
    return best, best_rank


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
    df: pd.DataFrame, types: dict[str, str], synonyms: dict[str, list[str]],
    exact_only: frozenset[str] = frozenset(),
) -> dict[str, dict]:
    columns = list(df.columns)
    normalized_synonyms = {
        role: [normalize_name(s) for s in names] for role, names in synonyms.items() if role in ROLES
    }

    exact = frozenset(normalize_name(s) for s in exact_only)

    # candidates: (confidence, ranking score, synonym rank, column index, role)
    # The ranking score is the confidence before the 1.0 cap so a role-id match still outranks other exact ones.
    candidates: list[tuple[float, float, int, int, str]] = []
    for ci, column in enumerate(columns):
        name = normalize_name(column)
        for role, names in normalized_synonyms.items():
            spec = ROLES[role]
            if types.get(column) != spec.expected_type:
                continue
            score, rank = _name_score(name, names, exact)
            if name == role:
                score, rank = max(score, _ROLE_NAME_SCORE), -1
            if score == 0:
                continue
            ranking = round(score + _plausibility(df[column], spec), 2)
            candidates.append((min(1.0, ranking), ranking, rank, ci, role))

    result = {c: {"role": None, "confidence": 0.0} for c in columns}
    for confidence, _, _, ci, _ in candidates:
        column = columns[ci]
        result[column]["confidence"] = max(result[column]["confidence"], confidence)

    # Highest score first; ties go to the synonym listed earlier in the role, then the leftmost column. A column is used once, and so is a role
    # unless it is multi (then every confident column gets it).
    taken_roles: set[str] = set()
    taken_columns: set[int] = set()
    for confidence, _, _, ci, role in sorted(candidates, key=lambda c: (-c[1], c[2], c[3], c[4])):
        if ci in taken_columns or (role in taken_roles and not ROLES[role].multi):
            continue
        taken_roles.add(role)
        taken_columns.add(ci)
        if confidence >= ROLE_THRESHOLD:
            result[columns[ci]]["role"] = role
    return result
