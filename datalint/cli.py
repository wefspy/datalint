import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from datalint.cleaning import write_cleaned
from datalint.exceptions import DatalintError
from datalint.output import atomic_write
from datalint.reader import read_table
from datalint.report import build_report, render_report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="datalint")
    commands = parser.add_subparsers(required=True)
    profile = commands.add_parser("profile", help="составить отчет о качестве данных")
    profile.add_argument("file", metavar="FILE", type=Path, help="исходный CSV или XLSX")
    profile.add_argument(
        "--report", metavar="PATH", type=Path, help="записать отчет в файл (по умолчанию в stdout)"
    )
    profile.add_argument(
        "--format", choices=("text", "md", "markdown", "json"), default="text",
        help="формат отчета (по умолчанию text)",
    )
    profile.add_argument(
        "--clean", metavar="PATH", type=Path, help="записать очищенный CSV или XLSX"
    )
    profile.add_argument(
        "--group-by", metavar="COL", help="группировать по нормализованному имени колонки"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    path: Path = args.file
    try:
        paths = [p.resolve() for p in (path, args.report, args.clean) if p is not None]
        if len(set(paths)) != len(paths):
            parser.error("FILE, --report и --clean должны указывать на разные файлы")

        table = read_table(path)
        report = build_report(table, group_by=args.group_by)
        content = render_report(report, args.format).rstrip("\n") + "\n"
        if args.report is None:
            sys.stdout.write(content)
        else:
            path = args.report
            with atomic_write(path) as temporary:
                temporary.write_text(content, encoding="utf-8")
        if args.clean is not None:
            path = args.clean
            write_cleaned(table, path)
    except (DatalintError, OSError) as error:
        print(f"datalint: {path}: {error}", file=sys.stderr)
        return 1
    return 0
