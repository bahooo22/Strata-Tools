"""Проверить, что каждый профиль harness грузит DLL из того же каталога сборки, что и exe.

    python -X utf8 check_profile_build_dirs_2026-11-10.py            # все strata-профили
    python -X utf8 check_profile_build_dirs_2026-11-10.py --selftest

Зачем отдельная мера: в профиле два независимых пути к сборке — `exe` и `lib_dirs[0]`, и из
`lib_dirs` движок берёт `strata_kq.dll`. Правка, которая меняет только `exe`, оставляет прогон на
старом K-quant DLL: внешне «новая сборка», по факту смесь. Глаза по JSON тут уже подвели — разбор
по обратному слэшу резал пустую строку с обеих сторон и печатал ложное OK, поэтому путь берётся
через pathlib, а вердикт печатает SHA реально подставляемого DLL.

rc=1 — есть профиль, где loader не нашёл strata_kq.dll в каталоге exe: DLL тянется из lib_dirs,
либо DLL отсутствует вовсе, либо каталог сборки удалён (архивный профиль).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

CONFIG = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\config")


def parts(path: str) -> list[str]:
    return [p for p in path.replace("/", "\\").split("\\") if p not in ("", ".")]


def build_of(exe: str) -> str:
    """Имя каталога сборки из пути exe (последний компонент — сам файл)."""
    p = parts(exe)
    return p[-2] if len(p) >= 2 else "?"


def sha16(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else "НЕТ ФАЙЛА"


def resolve_dll(cfg: dict) -> tuple[str, pathlib.Path | None]:
    """Какой strata_kq.dll реально подставится, в том же порядке, что и serve.server.

    serve/server.py:4334-4337 кладёт lib_dirs в PATH префиксом, а :9751 добавляет в начало
    каталог сборки самого exe; на Windows каталог exe ищется заведомо первым. Поэтому «exe из
    build-a, lib_dirs=build» смесью не является: свой DLL у build-a есть, и он победит.
    """
    exe_dir = pathlib.PureWindowsPath(cfg["exe"].replace("/", "\\")).parent
    order = [pathlib.Path(str(exe_dir))] + [pathlib.Path(d.replace("/", "\\"))
                                            for d in (cfg.get("lib_dirs") or [])]
    for i, d in enumerate(order):
        cand = d / "strata_kq.dll"
        if cand.exists():
            return ("exe" if i == 0 else f"lib[{i - 1}]"), cand
    return ("нет нигде" if order[0].exists() else "сборка удалена"), None


def check_one(name: str, cfg: dict) -> tuple[str, str | None]:
    """Строка вердикта и проблема (None если всё сходится)."""
    exe_dir = build_of(cfg["exe"])
    src, dll = resolve_dll(cfg)
    if dll is None:
        if src == "сборка удалена":
            return (f"{name:<36} exe={exe_dir:<12}{'  АРХИВ':>16} "
                    f"(нет каталога {exe_dir})"), f"{name}: сборка {exe_dir} удалена"
        return (f"{name:<36} exe={exe_dir:<12}{'  НЕТ DLL':>16}"), \
               f"{name}: в {exe_dir} и lib_dirs нет strata_kq.dll"
    from_exe = src == "exe"
    mark = "ok" if from_exe else f"ЧУЗОЙ DLL:{src}"
    path = str(dll.parent.name)
    line = (f"{name:<36} exe={exe_dir:<12} dll={path:<12} {sha16(dll):<16} {mark}")
    return line, (None if from_exe else f"{name}: DLL из {path}, exe из {exe_dir}")


def inspect(pattern: str = "strata-*.json") -> tuple[list[str], list[str]]:
    bad, lines = [], []
    for cfg_path in sorted(CONFIG.glob(pattern)):
        line, problem = check_one(cfg_path.name, json.loads(cfg_path.read_text(encoding="utf-8")))
        lines.append(line)
        if problem:
            bad.append(problem)
    return bad, lines


def selftest() -> int:
    """Саботаж в памяти: loader-вердикт обязан ловиться, а норма — проходить.

    Писать временный профиль в harness/config нельзя — это git-дерево, и прерванный прогон оставил
    бы мусор в git status, поэтому подделки живут только в распарсенном dict.

    Проверяются три разных отказа, потому что прежний контроль ловил лишь сравнение строк и
    молча пропускал случай «свой DLL есть, а lib_dirs указывает на другую сборку»:
      1. exe из каталога без strata_kq.dll + lib_dirs с DLL  -> смесь, обязана быть поймана;
      2. exe из такого каталога + пустой lib_dirs             -> DLL нет нигде;
      3. exe из несуществующей сборки                         -> архивный профиль.
    """
    real = json.loads((CONFIG / "strata-ud-iq3s-64k.json").read_text(encoding="utf-8"))
    dll_build = pathlib.PureWindowsPath(real["lib_dirs"][0].replace("/", "\\")).parent
    no_dll_dir = CONFIG / "strata-q36.exe"          # каталог существует, DLL там нет
    gone_build = dll_build / "build-zz-selftest"    # каталога нет вообще

    cases = [("норма   (профиль как есть)", dict(real), None),
             ("саботаж1 (exe без своего DLL)", {**real, "exe": str(no_dll_dir)}, "ЧУЗОЙ DLL"),
             ("саботаж2 (DLL нет нигде)", {**real, "exe": str(no_dll_dir), "lib_dirs": []}, "НЕТ DLL"),
             ("саботаж3 (сборка удалена)", {**real, "exe": str(gone_build / "strata-q36.exe"),
                                            "lib_dirs": []}, "АРХИВ")]
    rc = 0
    for title, cfg, expect in cases:
        line, problem = check_one(title, cfg)
        got = "нет проблемы" if problem is None else line.split()[-1]
        if expect is None:
            ok = problem is None
        else:
            ok = problem is not None and expect in line
        print(f"{line}  | ожидаемо={expect or 'ok'} получено={got} -> "
              f"{'контроль пройден' if ok else 'КОНТРОЛЬ НЕ ПРОЙДЕН'}")
        rc |= 0 if ok else 1
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bad, lines = inspect()
    for line in lines:
        print(line)
    print(f"\nпрофилей проверено: {len(lines)}, проблемных: {len(bad)}")
    for b in bad:
        print("  [ПЛОХО]", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
