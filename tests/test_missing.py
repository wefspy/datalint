import pytest

from datalint.profile.missing import MissingStats, count_missing, is_missing
from datalint.table import Table


@pytest.mark.parametrize(
    "value",
    ["", "   ", "NA", "n/a", "NaN", "NULL", "None", "#N/A", "<NA>", "-", "Н/Д", " null "],
)
def test_missing_tokens(value: str) -> None:
    assert is_missing(value)


@pytest.mark.parametrize("value", ["0", "nothing", "--", "nan1", "нет", "False"])
def test_regular_values(value: str) -> None:
    assert not is_missing(value)


def test_count_missing_per_column() -> None:
    table = Table(
        columns=["id", "name", "price"],
        rows=[("1", "Анна", ""), ("2", "NULL", "10"), ("3", " ", "n/a"), ("4", "Борис", "5")],
    )
    assert count_missing(table) == {
        "id": MissingStats(0, 4),
        "name": MissingStats(2, 4),
        "price": MissingStats(2, 4),
    }


def test_columns_keep_order() -> None:
    table = Table(columns=["b", "a", "c"], rows=[("1", "2", "3")])
    assert list(count_missing(table)) == ["b", "a", "c"]


def test_malformed_rows_are_not_counted() -> None:
    table = Table(columns=["a", "b"], rows=[("", "1")], malformed=[(3, 1)])
    assert count_missing(table) == {"a": MissingStats(1, 1), "b": MissingStats(0, 1)}


def test_percent() -> None:
    assert MissingStats(1, 4).percent == 25.0
    assert MissingStats(3, 3).percent == 100.0


def test_table_without_rows() -> None:
    stats = count_missing(Table(columns=["a"]))
    assert stats == {"a": MissingStats(0, 0)}
    assert stats["a"].percent == 0.0
