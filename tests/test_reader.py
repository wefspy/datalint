import csv
from pathlib import Path

import pytest

from datalint.exceptions import EmptyFileError, UnsupportedFormatError
from datalint.reader import (
    CHUNK_SIZE,
    build_table,
    detect_delimiter,
    detect_encoding,
    iter_csv_rows,
)
from datalint.table import Row, Table

DATA = Path(__file__).parent / "data"


def write_bytes(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "data.csv"
    path.write_bytes(data)
    return path


@pytest.mark.parametrize(
    ("encoding", "expected"),
    [("utf-8", "utf-8-sig"), ("utf-8-sig", "utf-8-sig"), ("cp1251", "cp1251")],
)
def test_detect_encoding(tmp_path: Path, encoding: str, expected: str) -> None:
    path = write_bytes(tmp_path, "id;имя\n1;Анна\n".encode(encoding))
    assert detect_encoding(path) == expected


def test_encoding_is_checked_beyond_first_chunk(tmp_path: Path) -> None:
    text = "id;name\n" + "1;abc\n" * CHUNK_SIZE + "2;Анна\n"
    path = write_bytes(tmp_path, text.encode("cp1251"))
    assert detect_encoding(path) == "cp1251"


def test_undecodable_file(tmp_path: Path) -> None:
    path = write_bytes(tmp_path, b"id\n\x98\n")
    with pytest.raises(UnsupportedFormatError):
        detect_encoding(path)


@pytest.mark.parametrize(
    ("sample", "expected"),
    [
        ("id;name\n1;Анна\n", ";"),
        ("id,name\n1,Anna\n", ","),
        ("id\tname\n1\tAnna\n", "\t"),
        ("id|name\n1|Anna\n", "|"),
    ],
)
def test_detect_delimiter(sample: str, expected: str) -> None:
    assert detect_delimiter(sample) == expected


def test_semicolon_wins_over_decimal_comma() -> None:
    sample = "id;Цена, руб.\n1;1500,50\n2;200,00\n"
    assert detect_delimiter(sample) == ";"


def test_malformed_row_does_not_break_detection() -> None:
    sample = "id;имя;город\n1;Анна;Тула\n2;Борис\n3;Вера;Москва\n"
    assert detect_delimiter(sample) == ";"


def test_cut_last_line_does_not_break_detection() -> None:
    sample = "a;b;c;d\n" * 5 + "1;2"
    assert detect_delimiter(sample) == ";"


def test_leading_blank_lines_are_skipped() -> None:
    assert detect_delimiter("\n\nid;name\n1;Анна\n") == ";"


@pytest.mark.parametrize("sample", ["name\nAnna\nBoris\n", ""])
def test_single_column_falls_back_to_comma(sample: str) -> None:
    assert detect_delimiter(sample) == ","


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1251"])
def test_rows_are_decoded(tmp_path: Path, encoding: str) -> None:
    path = write_bytes(tmp_path, "id;имя\r\n1;Анна\r\n".encode(encoding))
    assert list(iter_csv_rows(path)) == [("id", "имя"), ("1", "Анна")]


def test_quoted_values(tmp_path: Path) -> None:
    text = 'id;клиент;адрес\n1;"ООО ""Ромашка""";"Тула;\nул. Ленина"\n'
    path = write_bytes(tmp_path, text.encode())
    rows = list(iter_csv_rows(path))
    assert rows[1] == ("1", 'ООО "Ромашка"', "Тула;\nул. Ленина")


def test_blank_lines_are_kept(tmp_path: Path) -> None:
    path = write_bytes(tmp_path, b"a;b\n\n1;2\n")
    assert list(iter_csv_rows(path)) == [("a", "b"), (), ("1", "2")]


def test_file_is_opened_on_first_row(tmp_path: Path) -> None:
    rows = iter_csv_rows(tmp_path / "missing.csv")
    with pytest.raises(FileNotFoundError):
        next(rows)


def test_unclosed_quote_is_reported(tmp_path: Path) -> None:
    text = 'id;имя\n1;"Анна\n' + "2;Борис\n" * csv.field_size_limit()
    path = write_bytes(tmp_path, text.encode())
    with pytest.raises(UnsupportedFormatError):
        list(iter_csv_rows(path))


def test_header_is_normalized() -> None:
    table = build_table([("ID", "Имя Клиента", "")])
    expected = Table(["id", "имя_клиента", "column_3"], renames=[(3, "", "column_3")])
    assert table == expected


def test_header_only_gives_table_without_rows() -> None:
    assert build_table([("a", "b")]) == Table(["a", "b"])


def test_rows_with_wrong_length_are_set_aside() -> None:
    records = [("a", "b"), ("1", "2"), ("3",), ("4", "5", "6"), ("7", "8")]
    table = build_table(records)
    assert table.rows == [("1", "2"), ("7", "8")]
    assert table.malformed == [(3, 1), (4, 3)]


def test_blank_rows_are_skipped_but_counted() -> None:
    records = [(), ("a", "b"), ("", ""), ("1", "2"), (" ",), ("3",)]
    table = build_table(records)
    assert table.columns == ["a", "b"]
    assert table.rows == [("1", "2")]
    assert table.malformed == [(6, 1)]


def test_multiline_value_counts_as_one_row(tmp_path: Path) -> None:
    path = write_bytes(tmp_path, b'a;b\n1;"x\ny"\n2\n')
    assert build_table(iter_csv_rows(path)).malformed == [(3, 1)]


@pytest.mark.parametrize("records", [[], [(), ("", " ")]])
def test_file_without_header_is_empty(records: list[Row]) -> None:
    with pytest.raises(EmptyFileError):
        build_table(records)


def test_read_orders() -> None:
    table = build_table(iter_csv_rows(DATA / "orders.csv"))
    assert table.columns == ["id", "имя_клиента", "город", "сумма_заказа"]
    assert len(table.rows) == 7
    assert table.rows[-1] == ("7", 'ООО "Ромашка"', "Москва", "1200")
    assert table.malformed == [(5, 3)]


def test_orders_in_cp1251_give_same_table(tmp_path: Path) -> None:
    text = (DATA / "orders.csv").read_text(encoding="utf-8")
    path = write_bytes(tmp_path, text.encode("cp1251"))
    expected = build_table(iter_csv_rows(DATA / "orders.csv"))
    assert build_table(iter_csv_rows(path)) == expected
