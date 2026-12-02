import subprocess
import sys


def test_package_runs_as_module() -> None:
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "datalint", "--help"],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    assert "profile" in result.stdout
