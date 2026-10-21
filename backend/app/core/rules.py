"""Rules shared by quality scoring, KPIs and analytics (kept dependency-free so any of them can import it)."""
import pandas as pd

MIN_GROUP_ROWS = 5  # a group or period backed by fewer rows could point at individual rows

MIN_VALID_DATE = pd.Timestamp("1900-01-01")


def max_valid_date() -> pd.Timestamp:
    """Tomorrow (midnight): a date later than this is a typo or a placeholder, not an event."""
    return pd.Timestamp.today().normalize() + pd.DateOffset(days=1)


def valid_date_mask(values: pd.Series, max_date: pd.Timestamp | None = None) -> pd.Series:
    """True where a parsed datetime lies within MIN_VALID_DATE..max_date (NaT is False)."""
    upper = max_valid_date() if max_date is None else max_date
    return (values >= MIN_VALID_DATE) & (values <= upper)
