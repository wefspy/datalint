import csv
from datetime import datetime, time
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook
from openpyxl.styles import Font

from datalint.exceptions import EmptyFileError, UnsupportedFormatError
from datalint.reader import (
    CHUNK_SIZE,
    READERS,
    build_table,
    cell_to_str,
    detect_delimiter,
    detect_encoding,
    iter_csv_rows,
    iter_excel_rows,
    read_table,
)
from datalint.table import Row, Table

DATA = Path(__file__).parent / "data"


def write_bytes(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "data.csv"
    path.write_bytes(data)
    return path


def write_xlsx(tmp_path: Path, rows: list[list[object]]) -> Path:
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    for row in rows:
        sheet.append(row)
    path = tmp_path / "data.xlsx"
    workbook.save(path)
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


@pytest.mark.parametrize("extension", READERS)
def test_file_is_opened_on_first_row(tmp_path: Path, extension: str) -> None:
    rows = READERS[extension](tmp_path / f"missing{extension}")
    with pytest.raises(FileNotFoundError):
        next(rows)


def test_unclosed_quote_is_reported(tmp_path: Path) -> None:
    text = 'id;имя\n1;"Анна\n' + "2;Борис\n" * csv.field_size_limit()
    path = write_bytes(tmp_path, text.encode())
    with pytest.raises(UnsupportedFormatError):
        list(iter_csv_rows(path))


@pytest.mark.parametrize("body", [b'1;"Anna\n2;Boris\n', b'1;"Anna"x\n'])
def test_short_csv_with_invalid_quotes_is_rejected(tmp_path: Path, body: bytes) -> None:
    path = write_bytes(tmp_path, b"id;name\n" + body)
    with pytest.raises(UnsupportedFormatError, match="CSV"):
        read_table(path)


def test_quoted_value_can_extend_past_delimiter_sample(tmp_path: Path) -> None:
    value = "x" * CHUNK_SIZE + "\nline;two"
    path = write_bytes(tmp_path, f'id;note\n1;"{value}"\n2;ok\n'.encode())
    table = read_table(path)
    assert table.rows == [("1", value), ("2", "ok")]
    assert table.row_numbers == [2, 3]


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
    assert table.row_numbers == [2, 5]
    assert table.malformed == [(3, 1), (4, 3)]


def test_blank_rows_are_skipped_but_counted() -> None:
    records = [(), ("a", "b"), ("", ""), ("1", "2"), (" ",), ("3",)]
    table = build_table(records)
    assert table.columns == ["a", "b"]
    assert table.rows == [("1", "2")]
    assert table.row_numbers == [4]
    assert table.malformed == [(6, 1)]


def test_multiline_value_counts_as_one_row(tmp_path: Path) -> None:
    path = write_bytes(tmp_path, b'a;b\n1;"x\ny"\n2\n')
    assert build_table(iter_csv_rows(path)).malformed == [(3, 1)]


@pytest.mark.parametrize("records", [[], [(), ("", " ")]])
def test_file_without_header_is_empty(records: list[Row]) -> None:
    with pytest.raises(EmptyFileError):
        build_table(records)


def test_read_orders() -> None:
    table = read_table(DATA / "orders.csv")
    assert table.columns == ["id", "имя_клиента", "город", "сумма_заказа"]
    assert len(table.rows) == 7
    assert table.rows[-1] == ("7", 'ООО "Ромашка"', "Москва", "1200")
    assert table.malformed == [(5, 3)]


def test_orders_in_cp1251_give_same_table(tmp_path: Path) -> None:
    text = (DATA / "orders.csv").read_text(encoding="utf-8")
    path = write_bytes(tmp_path, text.encode("cp1251"))
    assert read_table(path) == read_table(DATA / "orders.csv")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("Анна", "Анна"),
        (42, "42"),
        (True, "True"),
        (1500.0, "1500"),
        (0.1 + 0.2, "0.3"),
        (datetime(2024, 3, 15), "2024-03-15"),
        (datetime(2024, 3, 15, 14, 30), "2024-03-15 14:30:00"),
        (time(14, 30), "14:30:00"),
    ],
)
def test_cell_to_str(value: object, expected: str) -> None:
    assert cell_to_str(value) == expected


def test_short_rows_are_padded_to_sheet_width(tmp_path: Path) -> None:
    # write_only не записывает размер листа, и строки в файле остаются короткими
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet()
    for row in [["a", "b", "c"], [1, 2], [], [3, None, 5]]:
        sheet.append(row)
    path = tmp_path / "data.xlsx"
    workbook.save(path)
    rows = list(iter_excel_rows(path))
    assert rows == [("a", "b", "c"), ("1", "2", ""), ("", "", ""), ("3", "", "5")]


def test_formatted_empty_cells_do_not_widen_sheet(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.append(["a", "b"])
    sheet["D1"].font = Font(bold=True)
    path = tmp_path / "data.xlsx"
    workbook.save(path)
    assert list(iter_excel_rows(path)) == [("a", "b")]


def test_wrong_sheet_size_in_file_is_ignored(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path, [["a", "b"], [1, 2]])
    with ZipFile(path) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    sheet = "xl/worksheets/sheet1.xml"
    size = b'<dimension ref="A1:B2"'
    assert size in parts[sheet]
    parts[sheet] = parts[sheet].replace(size, b'<dimension ref="A1"')
    with ZipFile(path, "w") as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    assert list(iter_excel_rows(path)) == [("a", "b"), ("1", "2")]


def test_not_a_workbook_is_unsupported(tmp_path: Path) -> None:
    path = tmp_path / "data.xlsx"
    path.write_bytes(b"id;name\n1;Anna\n")
    with pytest.raises(UnsupportedFormatError):
        list(iter_excel_rows(path))


def test_read_excel_table(tmp_path: Path) -> None:
    path = write_xlsx(
        tmp_path,
        [
            ["ID", "Имя Клиента", "Дата заказа", "Сумма"],
            [1, "Анна", datetime(2024, 3, 15), 1500.5],
            [2, None, datetime(2024, 3, 16, 9, 30), 200],
        ],
    )
    expected = Table(
        ["id", "имя_клиента", "дата_заказа", "сумма"],
        rows=[
            ("1", "Анна", "2024-03-15", "1500.5"),
            ("2", "", "2024-03-16 09:30:00", "200"),
        ],
        row_numbers=[2, 3],
    )
    assert read_table(path) == expected


def test_value_right_of_header_adds_columns(tmp_path: Path) -> None:
    table = read_table(write_xlsx(tmp_path, [["a", "b"], [1, 2, None, "x"]]))
    assert table.columns == ["a", "b", "column_3", "column_4"]
    assert table.rows == [("1", "2", "", "x")]
    assert table.malformed == []


def test_empty_workbook_has_no_header(tmp_path: Path) -> None:
    with pytest.raises(EmptyFileError):
        read_table(write_xlsx(tmp_path, []))


def test_extension_is_case_insensitive(tmp_path: Path) -> None:
    path = tmp_path / "ORDERS.CSV"
    path.write_bytes((DATA / "orders.csv").read_bytes())
    assert read_table(path) == read_table(DATA / "orders.csv")


@pytest.mark.parametrize("name", ["data.xls", "data.txt", "data"])
def test_unknown_extension_is_rejected_before_opening(
    tmp_path: Path, name: str
) -> None:
    with pytest.raises(UnsupportedFormatError):
        read_table(tmp_path / name)
