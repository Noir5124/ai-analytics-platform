from uuid import uuid4

from app.datasets.storage import delete_stored, delete_user_dir, load_decrypted, store_encrypted


def test_storage_encrypts_at_rest(tmp_data_dir):
    p = store_encrypted(uuid4(), b"secret,data")
    assert b"secret" not in (tmp_data_dir / p).read_bytes()
    assert load_decrypted(p) == b"secret,data"


def test_delete_stored_and_missing_ok(tmp_data_dir):
    p = store_encrypted(uuid4(), b"x")
    delete_stored(p)
    assert not (tmp_data_dir / p).exists()
    delete_stored(p)


def test_delete_user_dir(tmp_data_dir):
    uid = uuid4()
    store_encrypted(uid, b"x")
    delete_user_dir(uid)
    assert not (tmp_data_dir / str(uid)).exists()
    delete_user_dir(uid)
