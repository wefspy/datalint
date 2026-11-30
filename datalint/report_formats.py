from __future__ import annotations

import html
import re
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datalint.report import Report


def _cell(value: object, markdown: bool) -> str:
    if value is None:
        return "нет данных"
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    if markdown:
        text = re.sub(r"([\\|`*_\[\]~])", r"\\\1", html.escape(text, quote=False))
        return text.replace("\n", "<br>")
    return text.replace("\t", "\\t").replace("\n", "\\n")


def render_readable(report: Report, *, markdown: bool) -> str:
    title = "Отчет о качестве данных"
    lines = [
        f"# {title}" if markdown else title,
        "",
        (
            f"Строк в профиле: {report.row_count}. Колонок: {len(report.columns)}. "
            f"Отложено строк: {len(report.malformed)}."
        ),
    ]

    def section(title: str, headers: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
        lines.extend(["", f"## {title}" if markdown else title, ""])
        start = len(lines)
        labels = [_cell(label, markdown) for label in headers]
        for row in rows:
            cells = [_cell(value, markdown) for value in row]
            if markdown:
                if len(lines) == start:
                    lines.append("| " + " | ".join(labels) + " |")
                    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
                lines.append("| " + " | ".join(cells) + " |")
            else:
                fields = (f"{label}: {cell}" for label, cell in zip(labels, cells, strict=True))
                lines.append("  ".join(fields))
        if len(lines) == start:
            lines.append("Нет данных.")

    section(
        "Профиль колонок",
        ("Колонка", "Тип", "Пропуски", "Проверено", "Несовпадения", "Типы значений"),
        (
            (
                name,
                stats.kind,
                f"{stats.missing} ({stats.missing_percent:.2f}%)",
                stats.checked,
                f"{stats.mismatched} ({stats.mismatch_percent:.2f}%)",
                ", ".join(f"{kind}: {count}" for kind, count in stats.counts.items()) or None,
            )
            for name, stats in report.columns.items()
        ),
    )
    section("Переименования", ("Позиция", "Исходное имя", "Новое имя"), report.renames)
    section("Отложенные строки", ("Строка файла", "Число значений"), report.malformed)
    section("Дубли строк", ("Строка повтора", "Первое вхождение"), report.duplicates)
    section("Константные колонки", ("Колонка",), ((name,) for name in report.constant_columns))
    section(
        "Границы выбросов (IQR)",
        ("Колонка", "Нижняя граница", "Верхняя граница"),
        ((name, stats.low, stats.high) for name, stats in report.outliers.items()),
    )
    section(
        "Выбросы",
        ("Колонка", "Строка файла", "Значение"),
        (
            (name, number, value)
            for name, stats in report.outliers.items()
            for number, value in stats.outliers
        ),
    )
    metrics = list(next(iter(report.description.values()), {}))
    section(
        "Числовая статистика",
        ["Колонка", *metrics],
        ([name, *(values[key] for key in metrics)] for name, values in report.description.items()),
    )
    if report.group_by is not None:
        names = list(report.groups[0].means) if report.groups else []
        section(
            f"Группировка по колонке «{_cell(report.group_by, markdown)}»",
            ["Значение группы", "Строк", *(f"Среднее ({name})" for name in names)],
            (
                [
                    group.key if group.key is not None else "(пропуск)",
                    group.rows,
                    *(group.means[name] for name in names),
                ]
                for group in report.groups
            ),
        )
    return "\n".join(lines) + "\n"
