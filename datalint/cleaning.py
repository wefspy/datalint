import csv
import re
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from datetime import datetime
from itertools import chain
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from datalint.exceptions import UnsupportedFormatError
from datalint.output import atomic_write
from datalint.profile.missing import is_missing
from datalint.profile.types import ColumnType, TypeStats, convert_value, infer_types
from datalint.table import Table

CleanValue = int | float | bool | datetime | str | None
CleanRow = tuple[CleanValue, ...]

EXCEL_MAX_ROWS = 1_048_576
EXCEL_MAX_COLUMNS = 16_384
EXCEL_MAX_TEXT_LENGTH = 32_767
EXCEL_MAX_EXACT_INTEGER = 999_999_999_999_999
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _clean_value(value: str, kind: ColumnType) -> CleanValue:
    converted = convert_value(value, kind)
    if converted is not None or is_missing(value):
        return converted
    return value.strip()


def clean_rows(
    table: Table, types: dict[str, TypeStats] | None = None
) -> Iterator[CleanRow]:
    """Приводит значения к типам и отдает первое вхождение каждой очищенной строки."""
    if types is None:
        types = infer_types(table)
    kinds = [types[name].kind for name in table.columns]
    seen: set[CleanRow] = set()
    for row in table.rows:
        cleaned = tuple(
            _clean_value(value, kind) for value, kind in zip(row, kinds, strict=True)
        )
        if cleaned not in seen:
            seen.add(cleaned)
            yield cleaned


def _write_csv(path: Path, columns: list[str], rows: Iterable[CleanRow]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        # В одноколоночном CSV кавычки защищают все варианты разделителя при чтении.
        writer = csv.writer(
            file,
            delimiter=";",
            quoting=csv.QUOTE_ALL if len(columns) == 1 else csv.QUOTE_MINIMAL,
        )
        writer.writerow(columns)
        writer.writerows(rows)


def _write_excel_cell(
    sheet: Worksheet, row: int, column: int, value: CleanValue
) -> None:
    if isinstance(value, int) and abs(value) > EXCEL_MAX_EXACT_INTEGER:
        value = str(value)
    if isinstance(value, str):
        if len(value) > EXCEL_MAX_TEXT_LENGTH:
            raise UnsupportedFormatError(
                "текст превышает допустимую длину ячейки .xlsx"
            )
        if INVALID_XML_TEXT.search(value):
            raise UnsupportedFormatError("текст содержит недопустимый символ для .xlsx")
    cell = sheet.cell(row, column, value)
    # openpyxl распознает строки с начальным '=' и коды ошибок автоматически.
    if isinstance(value, str):
        cell.data_type = "s"


def _write_xlsx(path: Path, columns: list[str], rows: Iterable[CleanRow]) -> None:
    if len(columns) > EXCEL_MAX_COLUMNS:
        raise UnsupportedFormatError("число колонок превышает предел .xlsx")
    with closing(Workbook(iso_dates=True)) as workbook:
        sheet = workbook.worksheets[0]
        for number, row in enumerate(chain((columns,), rows), start=1):
            if number > EXCEL_MAX_ROWS:
                raise UnsupportedFormatError("число строк превышает предел .xlsx")
            for column, value in enumerate(row, start=1):
                _write_excel_cell(sheet, number, column, value)
        with path.open("wb") as file:
            workbook.save(file)


WRITERS: dict[str, Callable[[Path, list[str], Iterable[CleanRow]], None]] = {
    ".csv": _write_csv,
    ".xlsx": _write_xlsx,
}


def write_cleaned(
    table: Table, path: Path, types: dict[str, TypeStats] | None = None
) -> None:
    writer = WRITERS.get(path.suffix.lower())
    if writer is None:
        supported = ", ".join(WRITERS)
        raise UnsupportedFormatError(
            f"неподдерживаемое расширение выходного файла, ожидается одно из: {supported}"
        )
    with atomic_write(path) as temporary:
        writer(temporary, table.columns, clean_rows(table, types))
