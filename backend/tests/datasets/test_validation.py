from app.datasets.validation import sanitize_filename, validate_upload
from tests.conftest import assert_app_error


def test_rejects_exe_extension():
    assert_app_error(lambda: validate_upload("a.exe", b"MZ", 10), "unsupported_type")


def test_rejects_oversize():
    assert_app_error(lambda: validate_upload("a.csv", b"a,b", 51 * 1024 * 1024), "file_too_large")


def test_rejects_renamed_text_as_xlsx():
    assert_app_error(lambda: validate_upload("a.xlsx", b"hello", 5), "content_mismatch")


def test_rejects_binary_as_csv():
    assert_app_error(lambda: validate_upload("a.csv", b"PK\x03\x04\x00\x00", 6), "content_mismatch")


def test_accepts_valid_kinds():
    assert validate_upload("a.CSV", b"a,b\n1,2", 7) == "csv"
    assert validate_upload("a.xlsx", b"PK\x03\x04rest", 8) == "xlsx"
    assert validate_upload("a.xls", bytes.fromhex("D0CF11E0A1B11AE1") + b"x", 9) == "xls"


def test_sanitize_strips_paths():
    assert sanitize_filename("../../etc/pass\x00wd.csv") == "passwd.csv"


def test_sanitize_windows_path_and_length():
    assert sanitize_filename("C:\\temp\\data.csv") == "data.csv"
    assert len(sanitize_filename("a" * 400 + ".csv")) == 255
