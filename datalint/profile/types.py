import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from math import isfinite

from datalint.profile.missing import is_missing
from datalint.table import Table


class ColumnType(StrEnum):
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    DATE = "date"
    STR = "str"
    EMPTY = "empty"


# Ведущий ноль ("007", "0123") - признак кода, а не числа: при приведении к int он пропал бы
INT_RE = re.compile(r"[+-]?(0|[1-9][0-9]*)")
FLOAT_RE = re.compile(r"[+-]?((0|[1-9][0-9]*)([.,][0-9]*)?|[.,][0-9]+)([eE][+-]?[0-9]+)?")
TRUE_TOKENS: frozenset[str] = frozenset({"true", "истина"})
BOOL_TOKENS = TRUE_TOKENS | {"false", "ложь"}
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%d.%m.%Y",
    "%d.%m.%Y %H:%M",
    "%d.%m.%Y %H:%M:%S",
)
# При равном числе значений побеждает тип правее: он принимает больше значений
TYPE_ORDER = (ColumnType.INT, ColumnType.FLOAT, ColumnType.BOOL, ColumnType.DATE, ColumnType.STR)


def _date_parts(value: str) -> time.struct_time | None:
    if not value[:1].isdigit():
        return None
    for fmt in DATE_FORMATS:
        try:
            return time.strptime(value, fmt)
        except ValueError:
            continue
    return None


def is_date(value: str) -> bool:
    return _date_parts(value) is not None


def value_type(value: str) -> ColumnType:
    """Тип одного непустого значения; значение уже без пробелов по краям."""
    if INT_RE.fullmatch(value):
        return ColumnType.INT
    if FLOAT_RE.fullmatch(value):
        return ColumnType.FLOAT
    if value.casefold() in BOOL_TOKENS:
        return ColumnType.BOOL
    if is_date(value):
        return ColumnType.DATE
    return ColumnType.STR


def fits(value_kind: ColumnType, column_kind: ColumnType) -> bool:
    return value_kind == column_kind or (
        value_kind == ColumnType.INT and column_kind == ColumnType.FLOAT
    )


def convert_value(value: str, kind: ColumnType) -> int | float | bool | datetime | str | None:
    """Приводит значение к типу колонки. Пропуски и ошибки приведения дают None."""
    value = value.strip()
    if is_missing(value):
        return None
    if kind == ColumnType.STR:
        return value
    if kind == ColumnType.INT and INT_RE.fullmatch(value):
        try:
            return int(value)
        except ValueError:
            return None
    if kind == ColumnType.FLOAT and FLOAT_RE.fullmatch(value):
        number = float(value.replace(",", "."))
        return number if isfinite(number) else None
    if kind == ColumnType.BOOL:
        token = value.casefold()
        return token in TRUE_TOKENS if token in BOOL_TOKENS else None
    if kind == ColumnType.DATE:
        parts = _date_parts(value)
        if parts is not None and parts.tm_sec < 60:
            # Входные форматы дат не содержат часовой пояс.
            return datetime(*parts[:6])  # noqa: DTZ001
    return None


def column_type(counts: Counter[ColumnType]) -> ColumnType:
    """Тип колонки - самый частый тип значений.

    Целые числа - частный случай дробных, поэтому в колонке, где есть
    дробные, целые засчитываются им.
    """
    if not counts:
        return ColumnType.EMPTY
    merged = counts.copy()
    if merged[ColumnType.FLOAT]:
        merged[ColumnType.FLOAT] += merged.pop(ColumnType.INT, 0)
    return max(merged, key=lambda kind: (merged[kind], TYPE_ORDER.index(kind)))


@dataclass(frozen=True)
class TypeStats:
    kind: ColumnType
    counts: Counter[ColumnType]

    @property
    def checked(self) -> int:
        return self.counts.total()

    @property
    def mismatched(self) -> int:
        return sum(n for kind, n in self.counts.items() if not fits(kind, self.kind))

    @property
    def mismatch_percent(self) -> float:
        if self.checked == 0:
            return 0.0
        return self.mismatched / self.checked * 100


def infer_types(table: Table) -> dict[str, TypeStats]:
    """Определяет тип каждой колонки за один проход по строкам; пропуски не учитываются."""
    counters: list[Counter[ColumnType]] = [Counter() for _ in table.columns]
    for row in table.rows:
        for pos, value in enumerate(row):
            if not is_missing(value):
                counters[pos][value_type(value.strip())] += 1
    return {
        name: TypeStats(column_type(counts), counts)
        for name, counts in zip(table.columns, counters, strict=True)
    }
