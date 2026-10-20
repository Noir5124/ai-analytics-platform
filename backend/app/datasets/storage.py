import shutil
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _root() -> Path:
    return Path(get_settings().DATA_DIR)


def _fernet() -> Fernet:
    return Fernet(get_settings().FILE_ENCRYPTION_KEY.encode())


def _resolve(rel_path: str) -> Path:
    root = _root().resolve()
    path = (root / rel_path).resolve()
    if root not in path.parents:
        raise ValueError("path escapes data directory")
    return path


def store_encrypted(user_id: UUID, raw: bytes) -> str:
    rel = Path(str(user_id)) / f"{uuid4()}.bin"
    path = _root() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_fernet().encrypt(raw))
    return rel.as_posix()


def load_decrypted(rel_path: str) -> bytes:
    return _fernet().decrypt(_resolve(rel_path).read_bytes())


def delete_stored(rel_path: str) -> None:
    _resolve(rel_path).unlink(missing_ok=True)


def delete_user_dir(user_id: UUID) -> None:
    shutil.rmtree(_resolve(str(user_id)), ignore_errors=True)
