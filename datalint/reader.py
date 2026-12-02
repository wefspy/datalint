import csv
import io
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import closing
from datetime import datetime, time
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook

from datalint.exceptions import EmptyFileError, UnsupportedFormatError
from datalint.headers import normalize_headers
from datalint.table import Row, Table

ENCODINGS = ("utf-8-sig", "cp1251")
DELIMITERS = (";", ",", "\t", "|")
CHUNK_SIZE = 64 * 1024


def _is_blank(record: Sequence[str]) -> bool:
    return not any(value.strip() for value in record)


def detect_encoding(path: Path) -> str:
    """Возвращает первую кодировку из ENCODINGS, в которой читается весь файл.

    UTF-8 проверяется первой: она строгая, и текст в Windows-1251 почти
    сразу дает в ней ошибку, а Windows-1251 читает почти любые байты.
    Проверяется весь файл, а не начало: первые тысячи строк выгрузки могут
    состоять из цифр и латиницы, которые в обеих кодировках одинаковы.
    """
    for encoding in ENCODINGS:
        try:
            with path.open(encoding=encoding) as file:
                while file.read(CHUNK_SIZE):
                    pass
        except UnicodeDecodeError:
            continue
        return encoding
    raise UnsupportedFormatError("кодировка файла не UTF-8 и не Windows-1251")


def detect_delimiter(sample: str) -> str:
    """Выбирает разделитель, при котором строки лучше всего совпадают с заголовком.

    Для каждого кандидата считается, сколько строк делятся на столько же
    значений, сколько заголовок. Кандидат должен делить заголовок хотя бы
    на две колонки, иначе файл считается одноколоночным и читается
    с запятой. При равенстве побеждает кандидат, стоящий в DELIMITERS
    раньше: точка с запятой первая, потому что в русских выгрузках запятая
    отделяет еще и дробную часть числа.
    """
    best, best_count = ",", 0
    for delimiter in DELIMITERS:
        reader = csv.reader(io.StringIO(sample, newline=""), delimiter=delimiter)
        records = [record for record in reader if not _is_blank(record)]
        if not records or len(records[0]) < 2:
            continue
        width = len(records[0])
        count = sum(len(record) == width for record in records)
        if count > best_count:
            best, best_count = delimiter, count
    return best


def iter_csv_rows(path: Path) -> Iterator[Row]:
    """Отдает строки файла по одной, включая пустые, чтобы не сбить нумерацию строк."""
    encoding = detect_encoding(path)
    with path.open(encoding=encoding, newline="") as file:
        delimiter = detect_delimiter(file.read(CHUNK_SIZE))
        file.seek(0)
        reader = csv.reader(file, delimiter=delimiter, strict=True)
        try:
            for record in reader:
                yield tuple(record)
        except csv.Error as error:
            raise UnsupportedFormatError(
                f"не удалось разобрать CSV: {error}"
            ) from error


def cell_to_str(value: object) -> str:
    """Переводит значение ячейки в строку; пустая ячейка - пустая строка.

    Excel хранит любое число как float и показывает не больше 15 значащих
    цифр, поэтому 1500.0 становится "1500", а 0.1 + 0.2 становится "0.3".
    Дата без времени хранится как полночь и выводится одной датой.
    """
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.15g}"
    if isinstance(value, datetime) and value.time() == time.min:
        return value.date().isoformat()
    return str(value)


def _filled_width(values: Sequence[object]) -> int:
    width = len(values)
    while width and values[width - 1] in (None, ""):
        width -= 1
    return width


def iter_excel_rows(path: Path) -> Iterator[Row]:
    """Отдает строки первого листа книги по одной, включая пустые.

    Пустые ячейки в файле не хранятся, поэтому каждая строка дополняется
    пустыми значениями до ширины листа - номера самой правой колонки, где
    есть хоть одно значение. Ширина считается отдельным проходом по листу:
    размер листа, записанный в самом файле, некоторые программы не пишут
    или пишут неверно.
    """
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except (BadZipFile, KeyError) as error:
        raise UnsupportedFormatError("файл не является книгой Excel .xlsx") from error
    with closing(workbook):
        sheet = workbook.worksheets[0]
        sheet.reset_dimensions()
        width = max(map(_filled_width, sheet.iter_rows(values_only=True)), default=0)
        for values in sheet.iter_rows(max_col=width, values_only=True):
            yield tuple(map(cell_to_str, values))


def build_table(records: Iterable[Row]) -> Table:
    """Собирает таблицу: первая непустая строка - заголовок, остальные - данные.

    Номера строк считаются с 1 вместе с пустыми строками, как в редакторе
    таблиц, поэтому номер отложенной строки совпадает с тем, что увидит
    пользователь, открыв файл.
    """
    numbered = (
        (number, record)
        for number, record in enumerate(records, start=1)
        if not _is_blank(record)
    )
    first = next(numbered, None)
    if first is None:
        raise EmptyFileError("файл пуст: нет строки заголовка")
    _, header = first
    columns, renames = normalize_headers(header)
    table = Table(columns, renames=renames)
    for number, record in numbered:
        if len(record) == len(columns):
            table.rows.append(record)
            table.row_numbers.append(number)
        else:
            table.malformed.append((number, len(record)))
    return table


READERS: dict[str, Callable[[Path], Iterator[Row]]] = {
    ".csv": iter_csv_rows,
    ".xlsx": iter_excel_rows,
}


def read_table(path: Path) -> Table:
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        supported = ", ".join(READERS)
        raise UnsupportedFormatError(
            f"неподдерживаемое расширение файла, ожидается одно из: {supported}"
        )
    return build_table(reader(path))
