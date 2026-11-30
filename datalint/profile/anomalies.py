import statistics
from dataclasses import dataclass
from math import isfinite

from datalint.profile.missing import is_missing
from datalint.profile.types import ColumnType, TypeStats, fits, value_type
from datalint.table import Row, Table

# (номер строки-повтора в файле, номер ее первого вхождения)
Duplicate = tuple[int, int]
# (номер строки в файле, значение)
Outlier = tuple[int, str]

IQR_FACTOR = 1.5
NUMERIC_TYPES: frozenset[ColumnType] = frozenset({ColumnType.INT, ColumnType.FLOAT})


def find_duplicates(table: Table) -> list[Duplicate]:
    """Находит строки, которые целиком повторяют одну из строк выше.

    Значения сравниваются как есть: строки, которые отличаются только
    пробелами, - разные.
    """
    first_seen: dict[Row, int] = {}
    duplicates: list[Duplicate] = []
    for row, number in zip(table.rows, table.row_numbers, strict=True):
        first = first_seen.setdefault(row, number)
        if first != number:
            duplicates.append((number, first))
    return duplicates


@dataclass(frozen=True)
class OutlierStats:
    low: float
    high: float
    outliers: list[Outlier]


def to_number(value: str) -> float:
    return float(value.replace(",", "."))


def _iqr_bounds(values: list[float]) -> tuple[float, float]:
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    spread = (q3 - q1) * IQR_FACTOR
    return q1 - spread, q3 + spread


def find_outliers(table: Table, types: dict[str, TypeStats]) -> dict[str, OutlierStats]:
    """Ищет выбросы в числовых колонках по правилу IQR.

    Границы - первый и третий квартили, раздвинутые на 1.5 межквартильных
    размаха. Значение за границами - выброс. Квартили считаются как в pandas
    и Excel (КВАРТИЛЬ.ВКЛ) по конечным числам подходящего типа.
    Для расчета нужны минимум два таких значения.
    """
    result: dict[str, OutlierStats] = {}
    for pos, name in enumerate(table.columns):
        kind = types[name].kind
        if kind not in NUMERIC_TYPES:
            continue
        numbers: list[tuple[int, str, float]] = []
        for row, number in zip(table.rows, table.row_numbers, strict=True):
            value = row[pos].strip()
            if not is_missing(value) and fits(value_type(value), kind):
                x = to_number(value)
                if isfinite(x):
                    numbers.append((number, value, x))
        if len(numbers) < 2:
            continue
        values = [x for _, _, x in numbers]
        low, high = _iqr_bounds(values)
        if not isfinite(low) or not isfinite(high):
            # Квартили и границы IQR меняются пропорционально масштабу.
            # Деление на 4 оставляет запас для промежуточных сумм.
            low, high = _iqr_bounds([x / 4 for x in values])
            low *= 4
            high *= 4
        outliers = [(number, value) for number, value, x in numbers if not low <= x <= high]
        result[name] = OutlierStats(low, high, outliers)
    return result


def find_constant_columns(table: Table) -> list[str]:
    """Колонки, где все непустые значения одинаковы (без учета пробелов по краям).

    Колонка из одних пропусков не константная: у нее свой тип empty.
    В таблице меньше чем из двух строк константных колонок не ищем:
    там одинаковы все колонки.
    """
    if len(table.rows) < 2:
        return []
    distinct: list[set[str]] = [set() for _ in table.columns]
    for row in table.rows:
        for pos, value in enumerate(row):
            values = distinct[pos]
            # двух разных значений достаточно, дальше колонку не собираем
            if len(values) < 2 and not is_missing(value):
                values.add(value.strip())
    return [
        name for name, values in zip(table.columns, distinct, strict=True) if len(values) == 1
    ]
