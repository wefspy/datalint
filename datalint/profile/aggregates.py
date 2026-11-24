import pandas as pd

from datalint.exceptions import ColumnNotFoundError
from datalint.profile.types import ColumnType, TypeStats, convert_value, infer_types
from datalint.table import Table

DTYPES = {
    ColumnType.INT: "Int64",
    ColumnType.FLOAT: "Float64",
    ColumnType.BOOL: "boolean",
    ColumnType.DATE: "datetime64[us]",
    ColumnType.STR: "string",
    ColumnType.EMPTY: "string",
}
INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1


def to_dataframe(table: Table, types: dict[str, TypeStats] | None = None) -> pd.DataFrame:
    if types is None:
        types = infer_types(table)
    columns = {}
    for pos, name in enumerate(table.columns):
        kind = types[name].kind
        values = [convert_value(row[pos], kind) for row in table.rows]
        if kind == ColumnType.INT:
            values = [
                value if isinstance(value, int) and INT64_MIN <= value <= INT64_MAX else None
                for value in values
            ]
        columns[name] = pd.Series(values, dtype=DTYPES[kind])
    return pd.DataFrame(columns)


def describe(frame: pd.DataFrame) -> pd.DataFrame:
    numeric = frame.select_dtypes(include="number")
    if len(numeric.columns) == 0:
        return pd.DataFrame()
    return numeric.describe()


def group_by(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    if column not in frame.columns:
        raise ColumnNotFoundError(f"колонка {column!r} не найдена")
    groups = frame.groupby(column, sort=False, dropna=False)
    numeric = [name for name in frame.select_dtypes(include="number").columns if name != column]
    means = groups[numeric].mean().add_suffix("_mean")
    return pd.concat([groups.size().rename("rows"), means], axis=1)
