"""Парковка первичников сводного отчёта в дереве витрины.

Зачем: план требует, чтобы каждая цифра имела якорь `файл:строка`, который проверяет
`docs\\scripts\\research\\check_anchors.py`. Эта мерка видит только дерево репозитория, а
первичники сетки лежали в хранилище `glm\\...\\_session\\` — 35 якорей SOURCEMAP получались
непроверяемыми. Копия в `artifacts\\benchmarks\\` делает их живыми в том же месте, где уже
лежат 243 прежних первичника.

Меры, которые скрипт обязан выдержать:
- копия побайтово равна источнику (sha1 до и после), иначе прогон красный и ничего не записано;
- одноимённый файл в дереве, но с другим содержимым — конфликт, а не «перезаписать»: скрипт
  падает, потому что молчаливая перезапись чужого первичника уничтожила бы данные;
- идемпотентность: повторный прогон копирует 0 файлов и остаётся зелёным.

Запуск:  python -X utf8 park_primaries_2026-11-11.py            # скопировать недостающее
         python -X utf8 park_primaries_2026-11-11.py --report   # только инвентарь, ничего не писать
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
REPO = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BENCH = REPO / "artifacts" / "benchmarks"
DATA = GLM / "2026-11-10_session" / "evolution-data.json"


def sha1(path: pathlib.Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def registry_paths(data: dict) -> list[str]:
    """Все `path` из реестра — обходим дерево, потому что точки живут в grid, q3, q3_profile,
    stock_ladder, ab и не все перечислены в одном месте."""
    found: list[str] = []

    def walk(o):
        if isinstance(o, dict):
            p = o.get("path")
            if isinstance(p, str) and p:
                found.append(p)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return sorted(set(found))


def needle_files(data: dict) -> list[str]:
    return sorted({f for r in data["needles"] for f in r.get("files", [])})


def locate(name: str) -> pathlib.Path | None:
    """Имя первичника ищем в каталогах сеансов хранилища; путь в реестре бывает свежее записи."""
    direct = GLM / "2026-11-10_session" / name
    if direct.is_file():
        return direct
    for session in sorted(GLM.glob("2026-*_session")):
        cand = session / name
        if cand.is_file():
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="только инвентарь, запись не производить")
    a = ap.parse_args()

    data = json.loads(DATA.read_text(encoding="utf-8"))
    wanted: list[pathlib.Path] = []
    missing: list[str] = []

    for raw in registry_paths(data):
        src = pathlib.Path(raw)
        if src.is_file():
            wanted.append(src)
        else:
            alt = locate(src.name)
            if alt is None:
                missing.append(raw)
            else:
                wanted.append(alt)

    for name in needle_files(data):
        src = locate(name)
        if src is None:
            missing.append(f"игла: {name}")
        else:
            wanted.append(src)

    wanted = sorted(set(wanted))
    BENCH.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    identical: list[str] = []
    conflicts: list[str] = []

    for src in wanted:
        dst = BENCH / src.name
        if dst.is_file():
            if sha1(src) == sha1(dst):
                identical.append(src.name)
            else:
                conflicts.append(src.name)
            continue
        if a.report:
            copied.append(src.name)
            continue
        tmp = dst.with_name(dst.name + ".part")
        shutil.copyfile(src, tmp)
        if sha1(src) != sha1(tmp):
            tmp.unlink(missing_ok=True)
            print(f"[ПЛОХО] {src.name}: копия не равна источнику сразу после записи")
            return 1
        tmp.replace(dst)
        copied.append(src.name)

    mode = "инвентарь" if a.report else "запись"
    print(f"режим: {mode}, нужно первичников: {len(wanted)}, скопировано: {len(copied)}, "
          f"уже байт-в-байт: {len(identical)}, конфликтов: {len(conflicts)}, не найдено: {len(missing)}")
    for name in conflicts:
        print(f"  КОНФЛИКТ: {name} в дереве существует и отличается от источника — не перезаписываем")
    for name in missing:
        print(f"  НЕТ ФАЙЛА: {name}")
    if conflicts or missing:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
