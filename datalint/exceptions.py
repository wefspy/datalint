class DatalintError(Exception):
    pass


class UnsupportedFormatError(DatalintError):
    pass


class EmptyFileError(DatalintError):
    pass


class ColumnNotFoundError(DatalintError):
    pass
