from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

import pytest
from openpyxl import Workbook, load_workbook

from datalint.cleaning import EXCEL_MAX_TEXT_LENGTH, clean_rows, write_cleaned
from datalint.exceptions import UnsupportedFormatError
from datalint.profile.types import infer_types
from datalint.reader import read_table
from datalint.table import Row, Table


def test_clean_rows_converts_values_before_removing_duplicates() -> None:
    original: list[Row] = [
        (" 1 ", "10,50", "ИСТИНА", "15.03.2024", "007", ""),
        ("+1", "10.5", "true", "2024-03-15", " 007 ", " N/A "),
        ("2", "20", "ЛОЖЬ", "16.03.2024 14:30", "008", " -- "),
        (" ошибка ", "много", "нет", "вчера", "009", "текст"),
    ]
    table = Table(
        columns=["id", "amount", "paid", "date", "code", "note"], rows=original.copy()
    )

    assert list(clean_rows(table, infer_types(table))) == [
        (1, 10.5, True, datetime(2024, 3, 15), "007", None),
        (2, 20.0, False, datetime(2024, 3, 16, 14, 30), "008", "--"),
        ("ошибка", "много", "нет", "вчера", "009", "текст"),
    ]
    assert table.rows == original


def test_write_csv_round_trip(tmp_path: Path) -> None:
    source = tmp_path / "original.csv"
    source.write_text(
        'ID;Цена, руб.;Клиент\n1;10,5;" ООО; Ромашка "\n+1;10.5;"ООО; Ромашка"\n'
        '2;N/A;"Тула;\nул. Ленина"\n3;20\n',
        encoding="utf-8",
        newline="",
    )
    path = tmp_path / "clean.CSV"
    table = read_table(source)
    assert table.malformed == [(5, 2)]

    write_cleaned(table, path)

    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    cleaned = read_table(path)
    assert cleaned.columns == ["id", "цена,_руб.", "клиент"]
    assert cleaned.rows == [
        ("1", "10.5", "ООО; Ромашка"),
        ("2", "", "Тула;\nул. Ленина"),
    ]
    assert cleaned.malformed == []


@pytest.mark.parametrize("name", ["клиент,имя", "клиент;имя", "клиент|имя"])
def test_write_single_column_csv_with_delimiters(tmp_path: Path, name: str) -> None:
    path = tmp_path / "clean.csv"
    table = Table(columns=[name], rows=[('ООО, "Ромашка"',)])
    write_cleaned(table, path)

    cleaned = read_table(path)
    assert cleaned.columns == table.columns
    assert cleaned.rows == table.rows


def test_write_xlsx_preserves_cell_types(tmp_path: Path) -> None:
    path = tmp_path / "clean.XLSX"
    table = Table(
        columns=["id", "amount", "paid", "date", "code", "note"],
        rows=[
            ("1", "10,5", "ИСТИНА", "15.03.2024", "007", "=1+2"),
            ("1234567890123456", "n/a", "false", "01.01.0001", "008", "#DIV/0!"),
        ],
    )
    write_cleaned(table, path)

    with closing(load_workbook(path, data_only=True, read_only=True)) as workbook:
        rows = list(workbook.worksheets[0].values)
    assert rows == [
        tuple(table.columns),
        (1, 10.5, True, datetime(2024, 3, 15), "007", "=1+2"),
        ("1234567890123456", None, False, datetime(1, 1, 1), "008", "#DIV/0!"),
    ]
    assert type(rows[1][2]) is bool
    assert type(rows[2][2]) is bool


@pytest.mark.parametrize("extension", [".csv", ".xlsx"])
def test_write_header_without_rows(tmp_path: Path, extension: str) -> None:
    path = tmp_path / f"clean{extension}"
    table = Table(columns=["a", "b"])
    write_cleaned(table, path)
    assert read_table(path) == table


@pytest.mark.parametrize(
    "text", ["a\x00b", "a\ufffeb", "a" * (EXCEL_MAX_TEXT_LENGTH + 1)]
)
def test_write_xlsx_preserves_existing_output_on_error(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "clean.xlsx"
    original = Table(columns=["note"], rows=[("старое значение",)])
    write_cleaned(original, path)
    previous_bytes = path.read_bytes()

    with pytest.raises(UnsupportedFormatError, match=r"\.xlsx"):
        write_cleaned(Table(columns=["note"], rows=[(text,)]), path)

    assert path.read_bytes() == previous_bytes
    assert list(tmp_path.iterdir()) == [path]


def test_write_unknown_extension(tmp_path: Path) -> None:
    path = tmp_path / "clean.xls"
    with pytest.raises(UnsupportedFormatError, match="выходного файла"):
        write_cleaned(Table(columns=["id"]), path)
    assert not path.exists()


def test_write_xlsx_cleans_up_partial_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "clean.xlsx"

    def fail_save(_workbook: Workbook, file: BinaryIO) -> None:
        file.write(b"partial")
        raise OSError("save failed")

    monkeypatch.setattr(Workbook, "save", fail_save)
    with pytest.raises(OSError, match="save failed"):
        write_cleaned(Table(columns=["note"]), path)

    assert list(tmp_path.iterdir()) == []
