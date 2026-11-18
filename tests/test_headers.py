import pytest

from datalint.headers import normalize_column, normalize_headers


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Дата  Создания ", "дата_создания"),
        ("ID", "id"),
        ("customer--name", "customer_name"),
        ("__total_sum__", "total_sum"),
        ("a - b _ c", "a_b_c"),
        ("Цена, руб.", "цена,_руб."),
        ("first\tname", "first_name"),
        ("  ", ""),
        ("", ""),
    ],
)
def test_normalize_column(raw: str, expected: str) -> None:
    assert normalize_column(raw) == expected


def test_empty_header_list() -> None:
    assert normalize_headers([]) == ([], [])


def test_clean_names_are_not_logged() -> None:
    names, renames = normalize_headers(["Дата Создания", "ID"])
    assert names == ["дата_создания", "id"]
    assert renames == []


def test_empty_and_duplicate_names_are_renamed() -> None:
    raw = ["Дата Создания", "ID", "  ", "Дата  Создания"]
    names, renames = normalize_headers(raw)
    assert names == ["дата_создания", "id", "column_3", "дата_создания_2"]
    assert renames == [(3, "  ", "column_3"), (4, "Дата  Создания", "дата_создания_2")]


def test_duplicates_get_first_free_suffix() -> None:
    names, renames = normalize_headers(["a", "a", "a", "a_3"])
    assert names == ["a", "a_2", "a_4", "a_3"]
    assert renames == [(2, "a", "a_2"), (3, "a", "a_4")]


def test_generated_name_skips_original_to_the_right() -> None:
    names, _ = normalize_headers(["a", "a", "a_2"])
    assert names == ["a", "a_3", "a_2"]


def test_empty_name_skips_existing_column_name() -> None:
    names, renames = normalize_headers(["x", "y", "  ", "Column 3"])
    assert names == ["x", "y", "column_3_2", "column_3"]
    assert renames == [(3, "  ", "column_3_2")]


def test_result_is_unique_for_many_duplicates() -> None:
    raw = ["a"] * 1000 + [f"a_{i}" for i in range(2, 500)]
    names, renames = normalize_headers(raw)
    assert len(names) == len(set(names)) == len(raw)
    assert len(renames) == 999
