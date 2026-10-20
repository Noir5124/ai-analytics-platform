import csv
import io
import warnings
import zipfile

import pandas as pd
from charset_normalizer import from_bytes

from app.core.errors import AppError

# openpyxl warns on workbooks without a default style; harmless, and catch_warnings() is not thread-safe.
warnings.filterwarnings("ignore", message="Workbook contains no default style", category=UserWarning)

MAX_XLSX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024  # guards against decompression bombs

_DELIMITERS = ",;\t|"
_SNIFF_BYTES = 64 * 1024


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    best = from_bytes(raw).best()
    if best is not None:
        return str(best)
    return raw.decode("cp1252", errors="replace")


def _sniff_delimiter(text: str) -> str:
    sample = text[:_SNIFF_BYTES]
    try:
        return csv.Sniffer().sniff(sample, delimiters=_DELIMITERS).delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample.strip() else ""
        return max(_DELIMITERS, key=first_line.count)


def _clean_headers(columns) -> list[str]:
    seen: dict[str, int] = {}
    result = []
    for i, col in enumerate(columns, start=1):
        text = "" if col is None or (isinstance(col, float) and pd.isna(col)) else str(col).strip()
        name = text or f"column_{i}"
        if name in seen:
            seen[name] += 1
            candidate = f"{name}_{seen[name]}"
            while candidate in seen:
                seen[name] += 1
                candidate = f"{name}_{seen[name]}"
            name = candidate
        seen[name] = 1
        result.append(name)
    return result


def _read_csv(raw: bytes) -> pd.DataFrame:
    text = _decode(raw)
    delimiter = _sniff_delimiter(text)
    header = next(csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True), [])
    names = _clean_headers(header)
    _reject_extra_fields(text, delimiter, len(names))
    return pd.read_csv(
        io.StringIO(text), sep=delimiter, skipinitialspace=True, header=0, names=names, index_col=False
    )


def _reject_extra_fields(text: str, delimiter: str, width: int) -> None:
    """Rows wider than the header would silently misalign columns, so refuse the file."""
    for row in csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True):
        if len(row) > width:
            raise ValueError("row has more fields than the header")


def _check_xlsx_size(raw: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(info.file_size for info in archive.infolist()) > MAX_XLSX_UNCOMPRESSED_BYTES:
            raise ValueError("workbook is too large when uncompressed")


def _read_excel(raw: bytes, kind: str) -> pd.DataFrame:
    if kind == "xlsx":
        _check_xlsx_size(raw)
    engine = "openpyxl" if kind == "xlsx" else "xlrd"
    sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, engine=engine, header=None)
    for df in sheets.values():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if len(df) > 1 and df.shape[1] > 0:
            body = df.iloc[1:].reset_index(drop=True)
            body.columns = _clean_headers(df.iloc[0])
            return body.infer_objects()
    return pd.DataFrame()


def read_dataframe(raw: bytes, kind: str) -> pd.DataFrame:
    try:
        df = _read_csv(raw) if kind == "csv" else _read_excel(raw, kind)
    except pd.errors.EmptyDataError:
        raise AppError("empty_dataset", "The file contains no data.", 400) from None
    except Exception:
        raise AppError("parse_error", "The file could not be read.", 400) from None
    df = df.dropna(how="all")
    if df.shape[1] == 0 or len(df) == 0:
        raise AppError("empty_dataset", "The file contains no data rows.", 400)
    return df.reset_index(drop=True)
