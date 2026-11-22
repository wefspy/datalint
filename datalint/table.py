from dataclasses import dataclass, field

from datalint.headers import Rename

Row = tuple[str, ...]
# (номер строки в файле, число значений в ней)
MalformedRow = tuple[int, int]


@dataclass
class Table:
    columns: list[str]
    rows: list[Row] = field(default_factory=list)
    # row_numbers[i] - номер в файле строки rows[i]
    row_numbers: list[int] = field(default_factory=list)
    renames: list[Rename] = field(default_factory=list)
    malformed: list[MalformedRow] = field(default_factory=list)
