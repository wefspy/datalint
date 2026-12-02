import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

from datalint.cli import main
from datalint.reader import read_table

ORDERS = Path(__file__).parent / "data" / "orders.csv"


def test_profile_command_writes_grouped_report_and_cleaned_workbook(tmp_path: Path) -> None:
    report = tmp_path / "отчет о заказах.json"
    cleaned = tmp_path / "заказы.xlsx"
    result = subprocess.run(
        [
            sys.executable, "-X", "utf8", "-m", "datalint", "profile", str(ORDERS),
            "--report", str(report), "--format", "json", "--clean", str(cleaned),
            "--group-by", "город",
        ],
        capture_output=True, encoding="utf-8", check=True,
    )
    assert result.stdout == result.stderr == ""
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["row_count"] == 7
    assert data["malformed"] == [[5, 3]]
    assert data["duplicates"] == [[7, 4]]
    assert {g["key"]: g["rows"] for g in data["groups"]} == {
        "Екатеринбург": 1, "Тольятти": 2, None: 3, "Москва": 1,
    }
    assert [row[0] for row in read_table(cleaned).rows] == ["1", "2", "3", "5", "6", "7"]


@pytest.mark.parametrize(
    ("options", "heading"),
    [([], "Отчет о качестве данных"), (["--format", "md"], "# Отчет о качестве данных")],
)
def test_profile_prints_to_stdout(
    options: list[str], heading: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["profile", str(ORDERS), *options]) == 0
    output = capsys.readouterr()
    assert output.out.splitlines()[0] == heading
    assert output.err == ""


def test_missing_input_sets_process_status(tmp_path: Path) -> None:
    source = tmp_path / "missing.csv"
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "datalint", "profile", str(source)],
        capture_output=True, encoding="utf-8", check=False,
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert str(source) in result.stderr
    assert "Traceback" not in result.stderr


def test_zip_without_workbook_reports_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "archive.xlsx"
    with ZipFile(source, "w") as archive:
        archive.writestr("notes.txt", "orders")
    assert main(["profile", str(source)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert str(source) in output.err and "не является книгой Excel" in output.err


def test_unclosed_csv_quote_preserves_outputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "orders.csv"
    source.write_bytes(b'id;name\n1;Anna\n2;"Boris\n3;Vera\n')
    report = tmp_path / "report.md"
    cleaned = tmp_path / "clean.csv"
    report.write_bytes(b"previous report")
    cleaned.write_bytes(b"previous dataset")

    assert main(["profile", str(source), "--report", str(report), "--clean", str(cleaned)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert str(source) in output.err and "CSV" in output.err
    assert report.read_bytes() == b"previous report"
    assert cleaned.read_bytes() == b"previous dataset"


def test_unknown_group_leaves_report_intact(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "report.md"
    report.write_text("previous", encoding="utf-8")
    assert main(["profile", str(ORDERS), "--group-by", "склад", "--report", str(report)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert str(ORDERS) in output.err and "склад" in output.err
    assert report.read_text(encoding="utf-8") == "previous"


@pytest.mark.parametrize("option", ["--report", "--clean"])
def test_output_error_names_destination(
    tmp_path: Path, option: str, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "missing" / "output.csv"
    assert main(["profile", str(ORDERS), option, str(destination)]) == 1
    assert str(destination) in capsys.readouterr().err


@pytest.mark.parametrize(
    "options",
    [
        ["--report", "orders.csv"],
        ["--clean", "orders.csv"],
        ["--clean", "out.csv", "--report", "./out.csv"],
        ["--format", "html"],
    ],
)
def test_invalid_arguments_leave_source_intact(
    options: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    source = Path("orders.csv")
    original = ORDERS.read_bytes()
    source.write_bytes(original)
    with pytest.raises(SystemExit) as error:
        main(["profile", str(source), *options])
    assert error.value.code == 2
    assert source.read_bytes() == original
    assert list(tmp_path.iterdir()) == [tmp_path / source]
