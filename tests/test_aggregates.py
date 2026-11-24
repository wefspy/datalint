from datetime import datetime

import pandas as pd
import pytest

from datalint.exceptions import ColumnNotFoundError
from datalint.profile.aggregates import describe, group_by, to_dataframe
from datalint.profile.types import infer_types
from datalint.table import Table


def test_dataframe_uses_inferred_types() -> None:
    table = Table(
        columns=["id", "amount", "paid", "date", "code", "note"],
        rows=[
            (" 1 ", "10,5", "ИСТИНА", "15.03.2024 14:30", " 007 ", "-"),
            ("2", "20", "false", "2024-03-16", "008", " "),
            ("n/a", "1e400", "null", "2024-03-16 23:59:60", "42", "NULL"),
            ("ошибка", "много", "да", "вчера", "009", "н/д"),
        ],
    )
    frame = to_dataframe(table, infer_types(table))
    expected = pd.DataFrame(
        {
            "id": pd.Series([1, 2, None, None], dtype="Int64"),
            "amount": pd.Series([10.5, 20, None, None], dtype="Float64"),
            "paid": pd.Series([True, False, None, None], dtype="boolean"),
            "date": pd.Series(
                [datetime(2024, 3, 15, 14, 30), datetime(2024, 3, 16), None, None],
                dtype="datetime64[us]",
            ),
            "code": pd.Series(["007", "008", "42", "009"], dtype="string"),
            "note": pd.Series([None] * 4, dtype="string"),
        }
    )
    pd.testing.assert_frame_equal(frame, expected)
    assert table.rows[0][0] == " 1 "


def test_dataframe_preserves_representable_integers() -> None:
    table = Table(
        columns=["id"],
        rows=[("9007199254740993",), ("9223372036854775807",), ("9223372036854775808",)],
    )
    expected = pd.Series([9007199254740993, 9223372036854775807, None], dtype="Int64", name="id")
    pd.testing.assert_series_equal(to_dataframe(table)["id"], expected)


def test_describe_uses_numeric_columns_and_ignores_invalid_values() -> None:
    table = Table(
        columns=["amount", "paid", "city"],
        rows=[("1,5", "true", "Тула"), ("2,5", "false", "Тула"), ("много", "true", "Омск")],
    )
    summary = describe(to_dataframe(table))
    assert list(summary.columns) == ["amount"]
    assert summary.loc["count", "amount"] == 2
    assert summary.loc["mean", "amount"] == 2
    assert summary.loc["25%", "amount"] == 1.75


@pytest.mark.parametrize("rows", [[], [("Тула",)]])
def test_describe_without_numbers_is_empty(rows: list[tuple[str, ...]]) -> None:
    frame = to_dataframe(Table(columns=["city"], rows=rows))
    assert frame.shape == (len(rows), 1)
    assert describe(frame).shape == (0, 0)


def test_group_by_counts_all_rows_and_averages_valid_numbers() -> None:
    table = Table(
        columns=["city", "amount", "paid"],
        rows=[
            ("Тула", "10", "false"),
            ("Омск", "30", "false"),
            (" Тула ", "20", "false"),
            ("Тула", "много", "true"),
            ("n/a", "40", "true"),
            ("Пермь", "-", "false"),
        ],
    )
    summary = group_by(to_dataframe(table), "city")
    expected = pd.DataFrame(
        {"rows": [3, 1, 1, 1], "amount_mean": pd.array([15, 30, 40, None], dtype="Float64")},
        index=pd.Index(["Тула", "Омск", None, "Пермь"], dtype="string", name="city"),
    )
    pd.testing.assert_frame_equal(summary, expected)


def test_group_by_excludes_numeric_key_from_means() -> None:
    frame = to_dataframe(Table(columns=["id"], rows=[("2",), ("1",), ("2",)]))
    expected = pd.DataFrame({"rows": [2, 1]}, index=pd.Index([2, 1], dtype="Int64", name="id"))
    pd.testing.assert_frame_equal(group_by(frame, "id"), expected)


def test_group_by_unknown_column() -> None:
    frame = to_dataframe(Table(columns=["city"]))
    with pytest.raises(ColumnNotFoundError, match="город"):
        group_by(frame, "город")
