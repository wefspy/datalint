import json
import re
from datetime import datetime

import pytest

from datalint.exceptions import ColumnNotFoundError, UnsupportedFormatError
from datalint.profile.types import ColumnType
from datalint.reader import build_table
from datalint.report import Report, build_report, render_report


@pytest.fixture
def price_report() -> Report:
    table = build_table([
        ("Цена", ""),
        ("1", "Тула"),
        ("2", "Тула"),
        (),
        ("лишнее",),
        ("2", "Тула"),
        ("3", "Тула"),
        ("4", "Тула"),
        ("100", "Тула"),
        ("н/д", "Тула"),
        ("ошибка", "Тула"),
    ])
    return build_report(table)


def test_report_summarizes_valid_rows_and_keeps_source_positions(price_report: Report) -> None:
    assert price_report.row_count == 8
    assert list(price_report.columns) == ["цена", "column_2"]
    price = price_report.columns["цена"]
    assert price.kind == ColumnType.INT
    assert price.counts == {ColumnType.INT: 6, ColumnType.STR: 1}
    assert (price.missing, price.missing_percent) == (1, 12.5)
    assert (price.checked, price.mismatched) == (7, 1)
    assert price.mismatch_percent == pytest.approx(100 / 7)
    assert price_report.renames == [(2, "", "column_2")]
    assert price_report.malformed == [(5, 1)]
    assert price_report.duplicates == [(6, 3)]
    assert price_report.constant_columns == ["column_2"]
    outliers = price_report.outliers["цена"]
    assert outliers.outliers == [(9, "100")]
    assert (outliers.low, outliers.high) == (-0.625, 6.375)
    assert list(price_report.description) == ["цена"]
    assert price_report.description["цена"]["count"] == 6
    assert price_report.description["цена"]["mean"] == pytest.approx(112 / 6)
    assert price_report.group_by is None
    assert price_report.groups == []


def test_report_with_only_header() -> None:
    report = build_report(build_table([("Город",)]), group_by="город")
    assert report.row_count == 0
    assert report.columns["город"].kind == ColumnType.EMPTY
    assert report.columns["город"].missing_percent == 0
    assert report.columns["город"].mismatch_percent == 0
    assert report.description == {}
    assert report.outliers == {}
    assert report.group_by == "город"
    assert report.groups == []
    assert "город" in render_report(report, "text")
    assert "город" in render_report(report, "md")
    assert json.loads(render_report(report, "json"))["groups"] == []


def test_group_names_do_not_collide_with_computed_fields() -> None:
    table = build_table([
        ("rows", "price", "price_mean"),
        ("9007199254740993", "10", "100"),
        ("1", "-", "-"),
        ("9007199254740993", "20", "400"),
    ])
    groups = build_report(table, group_by="rows").groups
    assert [(group.key, group.rows, group.means) for group in groups] == [
        (9007199254740993, 2, {"price": 15, "price_mean": 250}),
        (1, 1, {"price": None, "price_mean": None}),
    ]


def reject_nonfinite(token: str) -> None:
    raise ValueError(f"Недопустимое в JSON число {token}")


def test_json_keeps_dates_counts_and_null_aggregates() -> None:
    table = build_table([
        ("дата", "цена"), ("15.03.2024 14:30", "2,5"), ("null", "null"),
    ])
    data = json.loads(
        render_report(build_report(table, "дата"), "json"), parse_constant=reject_nonfinite
    )
    assert data["row_count"] == 2
    assert data["columns"]["цена"]["counts"] == {"float": 1}
    assert data["columns"]["цена"]["missing_percent"] == 50
    assert data["description"]["цена"]["std"] is None
    first, second = data["groups"]
    assert datetime.fromisoformat(first["key"]) == datetime(2024, 3, 15, 14, 30)
    assert first["means"] == {"цена": 2.5}
    assert second == {"key": None, "rows": 1, "means": {"цена": None}}


def test_json_group_keys_keep_boolean_type() -> None:
    table = build_table([("оплачено",), ("истина",), ("false",), ("н/д",)])
    groups = json.loads(render_report(build_report(table, "оплачено"), "json"))["groups"]
    assert groups[0]["key"] is True
    assert groups[1]["key"] is False
    assert groups[2]["key"] is None


def test_missing_group_column_raises_project_error() -> None:
    with pytest.raises(ColumnNotFoundError, match="город"):
        build_report(build_table([("цена",)]), group_by="город")


def test_render_format_names(price_report: Report) -> None:
    assert render_report(price_report) == render_report(price_report, "text")
    assert render_report(price_report, "markdown") == render_report(price_report, "md")
    with pytest.raises(UnsupportedFormatError, match="html"):
        render_report(price_report, "html")


@pytest.mark.parametrize("output_format", ["text", "md"])
def test_readable_formats_show_anomaly_details(price_report: Report, output_format: str) -> None:
    output = render_report(price_report, output_format)
    duplicates = output.split("Дубли строк", 1)[1].strip().split("\n\n", 1)[0]
    outliers = output.split("Выбросы", 1)[1].strip().split("\n\n", 1)[0]
    assert re.search(r"\b6\b.*\b3\b", duplicates)
    assert re.search(r"цена.*\b9\b.*\b100\b", outliers)


def test_readable_formats_keep_group_values_on_one_line() -> None:
    table = build_table([("район", "остаток"), ("север|юг\nсклад", "17")])
    report = build_report(table, "район")
    text = render_report(report, "text")
    markdown = render_report(report, "md")
    assert text.startswith("Отчет о качестве данных")
    assert r"север|юг\nсклад" in text
    assert markdown.startswith("# Отчет о качестве данных")
    assert r"север\|юг<br>склад" in markdown
    for output in (text, markdown):
        assert "Группировка по" in output
        assert "район" in output
        assert "остаток" in output
        assert "17" in output
