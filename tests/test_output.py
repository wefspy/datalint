from pathlib import Path

import pytest

from datalint.output import atomic_write


def test_atomic_write_replaces_file_only_after_success(tmp_path: Path) -> None:
    path = tmp_path / "result.csv"
    path.write_bytes(b"old")

    with atomic_write(path) as temporary:
        assert temporary != path
        assert temporary.parent == path.parent
        temporary.write_bytes(b"new")
        assert path.read_bytes() == b"old"

    assert path.read_bytes() == b"new"
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_write_keeps_file_if_writing_fails(tmp_path: Path) -> None:
    path = tmp_path / "result.csv"
    path.write_bytes(b"old")

    with (
        pytest.raises(RuntimeError, match="write failed"),
        atomic_write(path) as temporary,
    ):
        temporary.write_bytes(b"partial")
        raise RuntimeError("write failed")

    assert path.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_write_cleans_up_if_replace_fails(tmp_path: Path) -> None:
    path = tmp_path / "result.csv"
    path.mkdir()

    with pytest.raises(OSError), atomic_write(path) as temporary:
        temporary.write_bytes(b"new")

    assert path.is_dir()
    assert list(tmp_path.iterdir()) == [path]
