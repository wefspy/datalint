import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def atomic_write(path: Path) -> Iterator[Path]:
    """Дает путь для записи рядом с файлом и заменяет его при успехе."""
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as file:
        temporary = Path(file.name)
    # Закрываем дескриптор до записи, чтобы временный файл можно было открыть на Windows.
    try:
        yield temporary
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
