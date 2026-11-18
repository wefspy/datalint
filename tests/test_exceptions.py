import pytest

from datalint.exceptions import (
    ColumnNotFoundError,
    DatalintError,
    EmptyFileError,
    UnsupportedFormatError,
)


@pytest.mark.parametrize(
    "error", [UnsupportedFormatError, EmptyFileError, ColumnNotFoundError]
)
def test_errors_share_base_class(error: type[DatalintError]) -> None:
    with pytest.raises(DatalintError, match="boom"):
        raise error("boom")
