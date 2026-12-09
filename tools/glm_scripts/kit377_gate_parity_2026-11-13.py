#!/usr/bin/env python3
"""Сверка двух формат-гейтов комплекта: того, что идёт внутри прогона, и наружного.

verify_zip.sh меряет архив внутри прогона, kit_release_asset_gate_*.py - выпущенный ассет
снаружи. Обе меры обязаны требовать одно и то же: нижнюю границу числа записей и список
обязательных файлов. Если списки разойдутся, зелёный вердикт одной меры перестанет
что-либо значить для другой, и заметить это будет нечем.

Коды: 0 - списки идентичны; 1 - расхождение (печатается симметричная разность);
2 - проверка не состоялась (файл не читается или список пуст).
"""
import re
import sys

SH = r"C:/Projects/Strata-3060Ti/engine/packaging/kit/ci/verify_zip.sh"
PY = r"E:/tmp/kit_release_asset_gate_2026-11-13.py"


def from_sh(path):
    try:
        txt = open(path, encoding="utf-8").read()
    except OSError as e:
        sys.exit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s: %s" % (path, e))
    m = re.search(r"NEED_DEFAULT=\((.*?)\)", txt, re.S)
    if not m:
        sys.exit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в %s нет NEED_DEFAULT" % path)
    names = [t for t in re.findall(r'"([^"]+)"', m.group(1)) if t.strip()]
    g = re.search(r"^MIN_ENTRIES=(\d+)", txt, re.M)
    return names, (int(g.group(1)) if g else None)


def from_py(path):
    try:
        txt = open(path, encoding="utf-8").read()
    except OSError as e:
        sys.exit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s: %s" % (path, e))
    m = re.search(r"^NEED = \[(.*?)^\]", txt, re.S | re.M)
    if not m:
        sys.exit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в %s нет списка NEED" % path)
    names = re.findall(r'"([^"]+)"', m.group(1))
    g = re.search(r"^MIN_ENTRIES = (\d+)", txt, re.M)
    return names, (int(g.group(1)) if g else None)


def main():
    sh_names, sh_min = from_sh(SH)
    py_names, py_min = from_py(PY)
    print("verify_zip.sh: записей=%d MIN_ENTRIES=%s" % (len(sh_names), sh_min))
    print("gate py:       записей=%d MIN_ENTRIES=%s" % (len(py_names), py_min))
    if not sh_names or not py_names or sh_min is None or py_min is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустой вход")
        return 2
    only_sh = [n for n in sh_names if n not in py_names]
    only_py = [n for n in py_names if n not in sh_names]
    print("порядок совпадает: %s" % (sh_names == py_names))
    print("множество совпадает: %s" % (set(sh_names) == set(py_names)))
    for n in only_sh:
        print("  только в verify_zip.sh: %s" % n)
    for n in only_py:
        print("  только в gate py:       %s" % n)
    if sh_min != py_min:
        print("  НИЖНЯЯ ГРАНИЦА РАЗНАЯ: %s против %s" % (sh_min, py_min))
    bad = bool(only_sh or only_py or sh_min != py_min)
    print("ИТОГ: %s" % ("расхождение - зелёный вердикт одной меры не значит ничего для другой"
                        if bad else "две меры требуют одного и того же"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
