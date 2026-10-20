import warnings

from app.datasets.reader import read_dataframe
from tests.conftest import assert_app_error, fixture_bytes


def test_reads_latin1_semicolon_csv():
    df = read_dataframe(fixture_bytes("latin1_semicolon.csv"), "csv")
    assert list(df.columns) == ["Café", "Montant", "Région"] and len(df) == 3


def test_dedupes_and_fills_headers():
    cols = list(read_dataframe(fixture_bytes("messy_headers.csv"), "csv").columns)
    assert cols == ["id", "column_2", "id_2", "amount"]


def test_header_only_csv_rejected():
    assert_app_error(lambda: read_dataframe(fixture_bytes("header_only.csv"), "csv"), "empty_dataset")


def test_empty_bytes_rejected():
    assert_app_error(lambda: read_dataframe(b"", "csv"), "empty_dataset")


def test_ragged_csv_rejected():
    assert_app_error(lambda: read_dataframe(fixture_bytes("ragged.csv"), "csv"), "parse_error")


def test_reads_xlsx():
    assert len(read_dataframe(fixture_bytes("tiny.xlsx"), "xlsx")) > 0


def test_xlsx_and_csv_comparable():
    x = read_dataframe(fixture_bytes("tiny.xlsx"), "xlsx")
    c = read_dataframe(b"name,qty\napple,3\npear,5\n", "csv")
    assert list(x.columns) == list(c.columns) and len(x) == len(c)


def test_fake_xlsx_is_parse_error():
    assert_app_error(lambda: read_dataframe(fixture_bytes("fake.xlsx"), "xlsx"), "parse_error")


def test_no_warnings_on_utf8_csv():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        df = read_dataframe(b"a,b\n1,x\n2,y\n", "csv")
    assert len(df) == 2


def test_xlsx_decompression_bomb_rejected(monkeypatch):
    import io
    import zipfile

    from app.datasets import reader

    monkeypatch.setattr(reader, "MAX_XLSX_UNCOMPRESSED_BYTES", 1000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 100_000)  # tiny once compressed
    assert len(buffer.getvalue()) < 1000
    assert_app_error(lambda: read_dataframe(buffer.getvalue(), "xlsx"), "parse_error")


def test_normal_xlsx_under_cap_still_reads(monkeypatch):
    from app.datasets import reader

    assert reader.MAX_XLSX_UNCOMPRESSED_BYTES == 500 * 1024 * 1024
    assert len(read_dataframe(fixture_bytes("tiny.xlsx"), "xlsx")) > 0
