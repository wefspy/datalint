from dataclasses import dataclass

from datalint.table import Table

# Сравниваются после strip() и casefold(), поэтому "NULL", " NaN " и "Н/Д" тоже пропуски
NA_TOKENS: frozenset[str] = frozenset(
    {"", "na", "n/a", "nan", "null", "none", "#n/a", "<na>", "-", "н/д"}
)


def is_missing(value: str) -> bool:
    return value.strip().casefold() in NA_TOKENS


@dataclass(frozen=True)
class MissingStats:
    count: int
    total: int

    @property
    def percent(self) -> float:
        if self.total == 0:
            return 0.0
        return self.count / self.total * 100


def count_missing(table: Table) -> dict[str, MissingStats]:
    """Считает пропуски в каждой колонке за один проход по строкам.

    Отложенные строки не учитываются: в них неизвестно, какое значение
    к какой колонке относится.
    """
    counts = [0] * len(table.columns)
    for row in table.rows:
        for pos, value in enumerate(row):
            if is_missing(value):
                counts[pos] += 1
    total = len(table.rows)
    return {
        name: MissingStats(count, total)
        for name, count in zip(table.columns, counts, strict=True)
    }
