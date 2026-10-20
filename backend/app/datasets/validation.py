import re
from pathlib import PurePosixPath
from typing import Literal

from app.core.config import get_settings
from app.core.errors import AppError

Kind = Literal["csv", "xlsx", "xls"]

_XLSX_MAGIC = b"PK\x03\x04"
_XLS_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")
_ALLOWED = {".csv": "csv", ".xlsx": "xlsx", ".xls": "xls"}
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def sanitize_filename(name: str) -> str:
    """Basename only, no control characters or path separators, at most 255 chars."""
    cleaned = _CONTROL_RE.sub("", name)
    base = PurePosixPath(cleaned.replace("\\", "/")).name
    base = base.strip().lstrip(".") if base in {".", ".."} else base.strip()
    return base[:255] or "upload"


def _looks_like_text(head: bytes) -> bool:
    return b"\x00" not in head[:8192]


def validate_upload(filename: str, head: bytes, size: int) -> Kind:
    ext = PurePosixPath(sanitize_filename(filename)).suffix.lower()
    kind = _ALLOWED.get(ext)
    if kind is None:
        raise AppError("unsupported_type", "Only .csv, .xlsx and .xls files are supported.", 415)
    max_bytes = get_settings().MAX_UPLOAD_MB * 1024 * 1024
    if size > max_bytes:
        raise AppError("file_too_large", f"File exceeds the {get_settings().MAX_UPLOAD_MB} MB limit.", 413)
    ok = {
        "xlsx": head.startswith(_XLSX_MAGIC),
        "xls": head.startswith(_XLS_MAGIC),
        "csv": _looks_like_text(head),
    }[kind]
    if not ok:
        raise AppError("content_mismatch", "File content does not match its extension.", 415)
    return kind
