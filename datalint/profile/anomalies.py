from datalint.table import Row, Table

# (номер строки-повтора в файле, номер ее первого вхождения)
Duplicate = tuple[int, int]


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
