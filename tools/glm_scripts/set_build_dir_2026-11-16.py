#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Переключить сборку, на которой носитель сетки поднимает движок, БЕЗ правки носителя.

Зачем: пользователь оставил развилку «сетку снимай на том же движке, что делала, или сделай
контрольный замер на старом и новом; если новый лучше - на новом» (16.11). Пути сборок были
зашиты константами `STRATA_BUILD` / `LLAMA_BIN`, поэтому «поехать на новом» означало править
носитель посреди съёмочного вечера - а очереди 4-11 стартуют своими планировщиками и переменной
окружения не наследуются. Теперь носитель читает ту же настройку из файла `E:\\tmp\\grid16\\build-dir.txt`
(окружение старее файла), и этот скрипт - единственный легальный способ его менять.

Что обязан понять человек перед переключением (скрипт печатает это сам):
  - новые записи артефакта получат поле `build` с именем каталога, прежние - без поля;
  - медиана клетки берёт точки ПОСЛЕДНЕЙ сборки, то есть после переключения цифры прежней
    сетки из свода уходят и сетку на новом движке надо снимать заново. Это не поломка сводки,
    а единственный способ не усреднить два движка в одном числе.

Запуск:   python -X utf8 glm/scripts/set_build_dir_2026-11-16.py --show
          python -X utf8 glm/scripts/set_build_dir_2026-11-16.py --strata F:\\tmp\\sync1636-build-strata
Контроль: python -X utf8 glm/scripts/set_build_dir_2026-11-16.py --selftest
Коды:     0 - применено и прочитано носителем, 1 - сборка не применена (нет exe, пустой путь,
            файл не записался), 2 - проверка не состоялась (носитель не загружается).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

SCRIPTS = pathlib.Path(__file__).resolve().parent
CARRIER = SCRIPTS / "grid16_run_2026-11-16.py"
KEYS = {"strata": "STRATA", "llama": "LLAMA"}


def carrier():
    spec = importlib.util.spec_from_file_location("g16_set_build", CARRIER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"носитель не загружается: {CARRIER}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def read_lines(path: pathlib.Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines() \
        if path.is_file() else []


def apply(edits: dict[str, str], path: pathlib.Path) -> list[str]:
    """Замена/добавление строк «КЛЮЧ=путь» с сохранением комментариев и порядка остальных."""
    lines = read_lines(path)
    out: list[str] = []
    done: set[str] = set()
    for raw in lines:
        name, sep, _ = raw.partition("=")
        key = name.split("#", 1)[0].strip().upper()
        if sep and key in edits:
            new_key = edits[key]
            out.append(f"{key}={new_key}")
            done.add(key)
        else:
            out.append(raw)
    for key, value in edits.items():
        if key not in done:
            out.append(f"{key}={value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return out


def check_exe(which: str, value: str, g16) -> str:
    """Годность пути до применения: битая сборка уронила бы ВСЕ последующие стадии молча."""
    if not value:
        return "пустой путь"
    p = pathlib.Path(value)
    exe = (p / "strata-q36.exe") if which == "strata" else (p / "llama-server.exe")
    return "" if exe.is_file() else f"нет {exe.name} в {p}"


def show(path: pathlib.Path, g16) -> int:
    print(f"файл сборок: {path} ({'есть' if path.is_file() else 'нет - дефолт носителя'})")
    for line in read_lines(path):
        if line.strip() and not line.strip().startswith("#"):
            print(f"  строка: {line}")
    print(f"носитель видит: strata={g16.STRATA_EXE}  ({'ЕСТЬ' if g16.STRATA_EXE.is_file() else 'НЕТ'})")
    print(f"                llama={g16.LLAMA_BIN / 'llama-server.exe'}")
    print(f"штамп в новых записях: build={g16.build_tag('strata')} / {g16.build_tag('llama')}")
    return 0


def run(a: argparse.Namespace, g16, path: pathlib.Path) -> int:
    edits = {KEYS[k]: str(getattr(a, k)).strip() for k in KEYS if getattr(a, k)}
    if not edits:
        if not a.show:
            print("нечем управлять: дали --show или --strata/--llama")
            return 1
        return show(path, g16)
    for k in KEYS:
        key = KEYS[k]
        if key in edits:
            bad = check_exe(k, edits[key], g16)
            if bad:
                print(f"ОТКАЗ ({key}): {bad} - файл НЕ изменён")
                return 1
    try:
        apply(edits, path)
    except OSError as exc:
        print(f"ОТКАЗ: файл {path} не записан - {exc}")
        return 1
    g16.BUILD_DIR_FILE = path
    for k in KEYS:
        key = KEYS[k]
        if key in edits:
            got = g16.path_from_file(key)
            if got != edits[key]:
                print(f"ОТКАЗ: носитель прочитал {key}={got!r}, ждали {edits[key]!r}")
                return 1
    print(f"применено: {json.dumps(edits, ensure_ascii=False)} - файл {path}")
    print("ПАМЯТЬ: новые записи пойдут с этим build, медиана клетки возьмёт только их; "
          "точки прежней сборки из свода уйдут, сетку на новом движке нужно переснимать.")
    return show(path, g16)


def selftest() -> int:
    import tempfile
    try:
        g16 = carrier()
    except RuntimeError as exc:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {exc}", file=sys.stderr)
        return 2
    checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="set-build-") as td:
        d = pathlib.Path(td)
        f = d / "build-dir.txt"
        # 1. создание с нуля: обе ноги, разбор носителем
        apply({"STRATA": r"F:\tmp\build-A", "LLAMA": r"F:\tmp\llama-A"}, f)
        g16.BUILD_DIR_FILE = f
        checks["creates_both_keys"] = (g16.path_from_file("STRATA") == r"F:\tmp\build-A"
                                       and g16.path_from_file("LLAMA") == r"F:\tmp\llama-A")
        # 2. замена одной ноги не плодит дублей и не трогает другую
        apply({"STRATA": r"F:\tmp\build-B"}, f)
        text = f.read_text(encoding="utf-8")
        checks["replaces_in_place"] = (text.count("STRATA=") == 1
                                       and g16.path_from_file("STRATA") == r"F:\tmp\build-B"
                                       and g16.path_from_file("LLAMA") == r"F:\tmp\llama-A")
        # 3. комментарии и порядок сохраняются
        f.write_text("# заметка вечера\nSTRATA=F:\\tmp\\build-A\n# хвост\n", encoding="utf-8")
        apply({"STRATA": r"F:\tmp\build-C"}, f)
        lines = f.read_text(encoding="utf-8").splitlines()
        checks["keeps_comments"] = lines[0].startswith("#") and lines[-1].startswith("#") \
            and g16.path_from_file("STRATA") == r"F:\tmp\build-C"
        # 4. ключ без значения и строка без «=» не считаются значением
        f.write_text("STRATA=\nПРОСТОСТРОКА\n", encoding="utf-8")
        checks["blank_and_bare_ignored"] = (g16.path_from_file("STRATA") == ""
                                            and g16.path_from_file("LLAMA") == "")
        # 5. саботаж: несуществующая сборка отвергнута, файл не тронут
        before = f.read_text(encoding="utf-8")
        rc = run(argparse.Namespace(strata=r"F:\tmp\нет-такой-сборки", llama=None, show=False), g16, f)
        checks["missing_exe_refused"] = rc == 1 and f.read_text(encoding="utf-8") == before
    ok = all(checks.values())
    print("set_build_dir:", "ok" if ok else "FAIL", "|",
          " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strata", default="", metavar="КАТАЛОГ",
                    help="каталог сборки Страты (тот, где лежит strata-q36.exe)")
    ap.add_argument("--llama", default="", metavar="КАТАЛОГ",
                    help="каталог bin ноги llama-server")
    ap.add_argument("--show", action="store_true", help="только напечатать, что видит носитель")
    ap.add_argument("--file", default="", metavar="ПУТЬ", help="тестовый файл вместо боевого")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if a.selftest:
        return selftest()
    try:
        g16 = carrier()
    except RuntimeError as exc:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {exc}", file=sys.stderr)
        return 2
    path = pathlib.Path(a.file) if a.file else g16.BUILD_DIR_FILE
    if a.file:
        g16.BUILD_DIR_FILE = path
    return run(a, g16, path)


if __name__ == "__main__":
    sys.exit(main())
