"""Serialise a fitted pipeline for encrypted storage and load it back. Files only ever come from our own store."""
import io

import joblib

from app.datasets.storage import load_decrypted


def dump_pipeline(pipeline) -> bytes:
    buf = io.BytesIO()
    joblib.dump(pipeline, buf, compress=3)
    return buf.getvalue()


def load_pipeline(model_path: str):
    """Decrypt (Fernet-authenticated, so tampered files fail) and unpickle the model stored at `model_path`."""
    return joblib.load(io.BytesIO(load_decrypted(model_path)))
