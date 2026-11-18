import subprocess
import sys


def test_package_runs_as_module() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "datalint"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "Hello World"
