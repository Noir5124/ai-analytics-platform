"""Spelling/case variants of the same category, shared by cleaning (rewrites them) and quality (counts them)."""

import pandas as pd


def variant_spellings(s: pd.Series) -> dict[str, str]:
    """{spelling: most frequent spelling} for values equal after strip/casefold/whitespace-collapse.
    A group is only reported when one spelling is strictly the most frequent; ties are left alone
    (there is no evidence which spelling is right)."""
    counts = s.value_counts()
    if counts.empty:
        return {}
    uniq = pd.DataFrame({"orig": counts.index.astype(str), "n": counts.to_numpy()})
    uniq["key"] = uniq["orig"].str.casefold().str.replace(r"\s+", " ", regex=True).str.strip()
    uniq["is_top"] = uniq["n"] == uniq.groupby("key")["n"].transform("max")
    unique_top = uniq.groupby("key")["is_top"].transform("sum") == 1
    canonical = uniq[uniq["is_top"] & unique_top].set_index("key")["orig"]
    uniq["canon"] = uniq["key"].map(canonical)
    changed = uniq[uniq["canon"].notna() & (uniq["orig"] != uniq["canon"])]
    return dict(zip(changed["orig"], changed["canon"]))


def variant_row_count(s: pd.Series) -> int:
    """Rows whose spelling cleaning would unify (exactly the rows `variant_spellings` maps)."""
    variants = variant_spellings(s)
    return int(s.map(variants).notna().sum()) if variants else 0
