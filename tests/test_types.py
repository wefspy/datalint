from collections import Counter

import pytest

from datalint.profile.types import (
    ColumnType,
    TypeStats,
    column_type,
    infer_types,
    value_type,
)
from datalint.table import Table

INT = ColumnType.INT
FLOAT = ColumnType.FLOAT
BOOL = ColumnType.BOOL
DATE = ColumnType.DATE
STR = ColumnType.STR
EMPTY = ColumnType.EMPTY


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", INT),
        ("42", INT),
        ("-7", INT),
        ("+15", INT),
        ("007", STR),
        ("1_000", STR),
        ("1.5", FLOAT),
        ("1500,50", FLOAT),
        ("-0.25", FLOAT),
        (".5", FLOAT),
        ("1e-07", FLOAT),
        ("2.5E+10", FLOAT),
        ("0.5", FLOAT),
        ("007.5", STR),
        ("nan", STR),
        ("inf", STR),
        ("1 500", STR),
        ("True", BOOL),
        ("FALSE", BOOL),
        ("ИСТИНА", BOOL),
        ("ложь", BOOL),
        ("2024-03-15", DATE),
        ("2024-03-15 14:30:00", DATE),
        ("15.03.2024", DATE),
        ("15.03.2024 14:30", DATE),
        ("15.03.2024 14:30:00", DATE),
        ("2024-02-31", STR),
        ("31.04.2024", STR),
        ("14:30:00", STR),
        ("20240315", INT),
        ("Анна", STR),
        ("да", STR),
    ],
)
def test_value_type(value: str, expected: ColumnType) -> None:
    assert value_type(value) == expected


def test_column_type_is_most_common() -> None:
    assert column_type(Counter({INT: 2, STR: 5, DATE: 1})) == STR


def test_ints_count_as_floats() -> None:
    assert column_type(Counter({INT: 6, FLOAT: 1, STR: 4})) == FLOAT


def test_ints_alone_stay_int() -> None:
    assert column_type(Counter({INT: 3, STR: 1})) == INT


def test_tie_prefers_more_general_type() -> None:
    assert column_type(Counter({INT: 2, STR: 2})) == STR
    assert column_type(Counter({BOOL: 1, DATE: 1})) == DATE


def test_column_without_values_is_empty() -> None:
    assert column_type(Counter()) == EMPTY


def test_mismatches() -> None:
    stats = TypeStats(FLOAT, Counter({INT: 5, FLOAT: 2, STR: 3}))
    assert stats.checked == 10
    assert stats.mismatched == 3
    assert stats.mismatch_percent == 30.0


def test_empty_column_has_no_mismatches() -> None:
    stats = TypeStats(EMPTY, Counter())
    assert stats.mismatched == 0
    assert stats.mismatch_percent == 0.0


def test_infer_types() -> None:
    table = Table(
        columns=["id", "price", "paid", "date", "name", "note"],
        rows=[
            ("1", "10,5", "TRUE", "2024-03-15", "Анна", ""),
            ("2", " 20 ", "FALSE", "15.03.2024", "Борис", "NULL"),
            ("3", "n/a", "ИСТИНА", "вчера", "42", " "),
        ],
    )
    assert infer_types(table) == {
        "id": TypeStats(INT, Counter({INT: 3})),
        "price": TypeStats(FLOAT, Counter({FLOAT: 1, INT: 1})),
        "paid": TypeStats(BOOL, Counter({BOOL: 3})),
        "date": TypeStats(DATE, Counter({DATE: 2, STR: 1})),
        "name": TypeStats(STR, Counter({STR: 2, INT: 1})),
        "note": TypeStats(EMPTY, Counter()),
    }


def test_columns_keep_order() -> None:
    table = Table(columns=["b", "a"], rows=[("1", "x")])
    assert list(infer_types(table)) == ["b", "a"]
