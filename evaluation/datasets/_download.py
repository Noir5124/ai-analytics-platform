"""Small download helpers with retries (the public archives time out now and then). Files land in the cache only."""
import io
import time
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

RETRIES = 4
USER_AGENT = "Mozilla/5.0 (fyp-evaluation-harness)"


def fetch_bytes(url: str, timeout: int = 180) -> bytes:
    last: Exception | None = None
    for attempt in range(RETRIES):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https URLs below
                return response.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"download failed after {RETRIES} attempts: {url} ({type(last).__name__})")


def cached_zip(url: str, dest: Path) -> zipfile.ZipFile:
    """The zip at `url`, downloaded once to `dest` (a file in the cache directory)."""
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(fetch_bytes(url))
    return zipfile.ZipFile(io.BytesIO(dest.read_bytes()))


def as_upload(df: pd.DataFrame) -> pd.DataFrame:
    """Dtypes as a user's CSV would arrive: categories become plain text. Values are never changed."""
    out = df.copy()
    for name in out.columns:
        if isinstance(out[name].dtype, pd.CategoricalDtype):
            out[name] = out[name].astype(object)
    return out
