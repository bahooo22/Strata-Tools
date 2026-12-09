#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мерка «строки рычагов в уложенном exe»: ищет ASCII-литералы в бинарнике побайтово.

Вызов: python -X utf8 knob5_flag_scan_2026-11-17.py <exe> [--flags f1,f2,...]
Вывод: одна строка на флаг `FOUND<TAB>количество<TAB>флаг` или `MISS<TAB>0<TAB>флаг`,
затем `итого флагов=N найден=M rc=<0|1>`; rc=1 если хоть один флаг не найден.

Самотест (--selftest) доказывает: на посаженном входе (несуществующий флаг) мерка обязана дать MISS.
"""
import argparse
import sys

DEFAULT = ["--super-chunk", "--fa", "--fa-tile", "--pinned-layers", "--read-windows",
           "knobs: defaults held", "is given, %s=%s is ignored",
           "takes %d .. %d, got %d: clamped", "knob %s = %d from %s (default %d)"]


def scan(data: bytes, needle: str) -> int:
    pat = needle.encode("ascii", "strict")
    n, i = len(pat), 0
    if n == 0:
        return 0
    out = 0
    while True:
        j = data.find(pat, i)
        if j < 0:
            return out
        out += 1
        i = j + 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("exe", nargs="?")
    ap.add_argument("--flags", default=None,
                    help="разделитель - '|', а не запятая: сами литералы содержат запятые")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    flags = a.flags.split("|") if a.flags else DEFAULT

    if a.selftest:
        blob = b"abc --super-chunk def --super-chunk ghi knob %s = %d from %s (default %d) is given, %s=%s is ignored"
        checks = [
            ("поиск находит двукратное вхождение", scan(blob, "--super-chunk"), 2),
            ("несуществующего флага мерка не выдумывает", scan(blob, "--no-such-flag"), 0),
            ("пустой шаблон даёт ноль", scan(blob, ""), 0),
            ("совпадение на границе буфера", scan(b"--fa", "--fa"), 1),
            # класс дефекта 17.11: разделитель списка не должен резать сами литералы (в них есть запятые)
            ("литерал с запятой ищется целиком", scan(blob, "is given, %s=%s is ignored"), 1),
            ("список по умолчанию сохраняет число элементов", len(DEFAULT), 9),
            ("запятая рвала бы литералы (мера на запятой даёт больше элементов)",
             len(",".join(DEFAULT).split(",")) > len(DEFAULT), True),
        ]
        bad = 0
        for name, got, want in checks:
            ok = got == want
            bad += 0 if ok else 1
            print("%s %s (получено %r, надо %r)" % ("ok  " if ok else "FAIL", name, got, want))
        print("самотест: проверок %d, провалов %d" % (len(checks), bad))
        return 1 if bad else 0

    if not a.exe:
        print("НЕТ ВХОДА: нужен путь к exe/dll (или --selftest)")
        return 2
    with open(a.exe, "rb") as fh:
        data = fh.read()
    flags = [f for f in flags if f]
    hit = 0
    print("файл %s , %d байт" % (a.exe, len(data)))
    for f in flags:
        c = scan(data, f)
        hit += 1 if c else 0
        print("%s\t%d\t%s" % ("FOUND" if c else "MISS", c, f))
    print("итого флагов=%d найден=%d rc=%d" % (len(flags), hit, 0 if hit == len(flags) else 1))
    return 0 if hit == len(flags) else 1


if __name__ == "__main__":
    sys.exit(main())
