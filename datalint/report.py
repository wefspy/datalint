import json
from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite

import pandas as pd

from datalint.exceptions import UnsupportedFormatError
from datalint.headers import Rename
from datalint.profile import aggregates
from datalint.profile.anomalies import (
    Duplicate,
    Outlier,
    find_constant_columns,
    find_duplicates,
    find_outliers,
)
from datalint.profile.missing import count_missing
from datalint.profile.types import ColumnType, infer_types
from datalint.report_formats import render_readable
from datalint.table import MalformedRow, Table


@dataclass(frozen=True)
class ColumnProfile:
    kind: ColumnType
    counts: dict[ColumnType, int]
    missing: int
    missing_percent: float
    checked: int
    mismatched: int
    mismatch_percent: float


@dataclass(frozen=True)
class ReportOutliers:
    low: float | None
    high: float | None
    outliers: list[Outlier]


@dataclass(frozen=True)
class GroupStats:
    key: str | int | float | bool | None
    rows: int
    means: dict[str, float | None]


@dataclass(frozen=True)
class Report:
    row_count: int
    columns: dict[str, ColumnProfile]
    renames: list[Rename]
    malformed: list[MalformedRow]
    duplicates: list[Duplicate]
    constant_columns: list[str]
    outliers: dict[str, ReportOutliers]
    description: dict[str, dict[str, float | None]]
    group_by: str | None
    groups: list[GroupStats]


def _finite(value: float | None) -> float | None:
    return value if value is not None and isfinite(value) else None


def _describe(frame: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    summary = aggregates.describe(frame)
    return {
        str(name): {str(metric): _finite(value) for metric, value in stats.items()}
        for name, stats in summary.to_dict().items()
    }


def _groups(frame: pd.DataFrame, column: str) -> list[GroupStats]:
    summary = aggregates.group_by(frame, column)
    result = []
    for key, record in zip(summary.index.tolist(), summary.to_dict("records"), strict=True):
        if pd.isna(key):
            key = None
        elif isinstance(key, datetime):
            key = key.isoformat()
        rows = int(record.pop("rows"))
        means = {str(name).removesuffix("_mean"): _finite(value) for name, value in record.items()}
        result.append(GroupStats(key, rows, means))
    return result


def build_report(table: Table, group_by: str | None = None) -> Report:
    types = infer_types(table)
    missing = count_missing(table)
    frame = aggregates.to_dataframe(table, types)
    columns = {
        name: ColumnProfile(
            kind=stats.kind,
            counts=dict(stats.counts),
            missing=missing[name].count,
            missing_percent=missing[name].percent,
            checked=stats.checked,
            mismatched=stats.mismatched,
            mismatch_percent=stats.mismatch_percent,
        )
        for name, stats in types.items()
    }
    outliers = {
        name: ReportOutliers(_finite(stats.low), _finite(stats.high), stats.outliers)
        for name, stats in find_outliers(table, types).items()
    }
    return Report(
        row_count=len(table.rows),
        columns=columns,
        renames=table.renames.copy(),
        malformed=table.malformed.copy(),
        duplicates=find_duplicates(table),
        constant_columns=find_constant_columns(table),
        outliers=outliers,
        description=_describe(frame),
        group_by=group_by,
        groups=_groups(frame, group_by) if group_by is not None else [],
    )


def render_report(report: Report, format: str = "text") -> str:
    if format == "json":
        return json.dumps(asdict(report), ensure_ascii=False, indent=2, allow_nan=False)
    if format in ("text", "md", "markdown"):
        return render_readable(report, markdown=format != "text")
    raise UnsupportedFormatError(f"неизвестный формат отчета {format!r}, доступны text, md, json")
