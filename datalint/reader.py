import csv
import io
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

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
        reader = csv.reader(file, delimiter=delimiter)
        try:
            for record in reader:
                yield tuple(record)
        except csv.Error as error:
            raise UnsupportedFormatError(
                f"не удалось разобрать CSV: {error}"
            ) from error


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
        else:
            table.malformed.append((number, len(record)))
    return table
