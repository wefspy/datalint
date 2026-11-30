from datalint.profile.anomalies import (
    OutlierStats,
    find_constant_columns,
    find_duplicates,
    find_outliers,
)
from datalint.profile.types import infer_types
from datalint.reader import build_table
from datalint.table import Row, Table


def make_table(columns: list[str], rows: list[Row]) -> Table:
    """Таблица, где строки данных идут в файле сразу за заголовком."""
    return Table(columns, rows=rows, row_numbers=list(range(2, len(rows) + 2)))


def test_duplicate_points_to_first_occurrence() -> None:
    table = make_table(
        ["id", "name"],
        [("1", "Анна"), ("2", "Борис"), ("1", "Анна"), ("1", "Анна"), ("2", "Борис")],
    )
    assert find_duplicates(table) == [(4, 2), (5, 2), (6, 3)]


def test_duplicates_use_line_numbers_from_file() -> None:
    table = build_table([("a", "b"), ("1", "2"), (), ("3",), ("1", "2")])
    assert find_duplicates(table) == [(5, 2)]


def test_whitespace_makes_rows_different() -> None:
    table = make_table(["name"], [("Анна",), (" Анна",)])
    assert find_duplicates(table) == []


def test_no_duplicates() -> None:
    table = make_table(["id"], [("1",), ("2",)])
    assert find_duplicates(table) == []


def test_outliers_by_iqr() -> None:
    table = make_table(["price"], [("1",), ("2",), ("3",), ("4",), ("100",)])
    # квартили 2 и 4, размах 2, границы 2 - 3 и 4 + 3
    assert find_outliers(table, infer_types(table)) == {
        "price": OutlierStats(-1.0, 7.0, [(6, "100")])
    }


def test_outliers_low_and_comma_decimal() -> None:
    rows: list[Row] = [("-50",), ("10,5",), ("11",), ("11,5",), ("12",), ("12,5",)]
    table = make_table(["x"], rows)
    stats = find_outliers(table, infer_types(table))["x"]
    assert stats.outliers == [(2, "-50")]


def test_outliers_skip_missing_and_mismatched_values() -> None:
    rows: list[Row] = [("1",), ("2",), ("",), ("много",), ("3",), ("4",)]
    table = make_table(["qty"], rows)
    stats = find_outliers(table, infer_types(table))["qty"]
    assert stats.outliers == []
    assert (stats.low, stats.high) == (-0.5, 5.5)


def test_outliers_only_in_numeric_columns() -> None:
    table = make_table(
        ["id", "name", "day"],
        [("1", "a", "2024-03-15"), ("2", "b", "2024-03-16"), ("3", "c", "2024-03-17")],
    )
    assert list(find_outliers(table, infer_types(table))) == ["id"]


def test_outliers_need_two_numbers() -> None:
    table = make_table(["x"], [("5",), ("",)])
    assert find_outliers(table, infer_types(table)) == {}


def test_outliers_skip_values_outside_float_range() -> None:
    table = make_table(["x"], [("1",), ("2",), ("3",), ("4",), ("100",), ("1e400",)])
    assert find_outliers(table, infer_types(table))["x"] == OutlierStats(-1.0, 7.0, [(6, "100")])


def test_large_equal_numbers_have_no_outliers() -> None:
    table = make_table(["x"], [("1e308",)] * 3)
    assert find_outliers(table, infer_types(table))["x"] == OutlierStats(1e308, 1e308, [])


def test_outlier_when_only_lower_bound_overflows() -> None:
    values = ["-1.7e308"] * 3 + ["-4.7e307"] * 3 + ["1.7e308"]
    table = make_table(["x"], [(value,) for value in values])
    stats = find_outliers(table, infer_types(table))["x"]
    assert stats.low == float("-inf")
    assert 1.37e308 < stats.high < 1.38e308
    assert stats.outliers == [(8, "1.7e308")]


def test_constant_columns() -> None:
    table = make_table(
        ["id", "country", "note", "empty"],
        [("1", "RU", "", ""), ("2", " RU", "x", "NULL"), ("3", "RU", "", "")],
    )
    assert find_constant_columns(table) == ["country", "note"]


def test_single_row_has_no_constant_columns() -> None:
    table = make_table(["a", "b"], [("1", "2")])
    assert find_constant_columns(table) == []
