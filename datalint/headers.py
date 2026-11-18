from collections.abc import Sequence

Rename = tuple[int, str, str]


def normalize_column(name: str) -> str:
    unified = name.lower().replace("-", " ").replace("_", " ")
    return "_".join(unified.split())


def normalize_headers(raw_names: Sequence[str]) -> tuple[list[str], list[Rename]]:
    """Нормализует имена колонок и делает их уникальными.

    Сгенерированное имя не может совпасть ни с уже выданным, ни с любым
    нормализованным исходным именем (даже стоящим правее), поэтому
    настоящая колонка никогда не теряет свое имя. Возвращает имена и журнал
    переименований (позиция с 1, исходное имя, новое имя).
    """
    normalized = [normalize_column(raw) for raw in raw_names]
    reserved = set(normalized)
    taken: set[str] = set()
    names: list[str] = []
    renames: list[Rename] = []
    # Для каждой основы помним следующий свободный суффикс, чтобы при
    # тысячах повторов не перебирать заново _2, _3, ...
    next_suffix: dict[str, int] = {}

    for pos, (raw, norm) in enumerate(zip(raw_names, normalized), start=1):
        if norm and norm not in taken:
            names.append(norm)
            taken.add(norm)
            continue
        base = norm or f"column_{pos}"
        candidate = base
        suffix = next_suffix.get(base, 2)
        while candidate in taken or candidate in reserved:
            candidate = f"{base}_{suffix}"
            suffix += 1
        next_suffix[base] = suffix
        names.append(candidate)
        taken.add(candidate)
        renames.append((pos, raw, candidate))

    return names, renames
