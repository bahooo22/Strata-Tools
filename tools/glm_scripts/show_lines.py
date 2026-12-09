#!/usr/bin/env python3
"""Печать содержимого строк по якорям вида «файл:строка» или «файл:N-M».

Нужен чтобы сверять смысл ссылки, а не только факт, что строка существует
(check_anchors.py проверяет механику, здесь — человекочитаемый контроль).

Запуск:  python show_lines.py <файл:строка> [<файл:строка> ...] [--width N]
Путь разрешается как в дереве, так и относительно STRATA_ROOT.
"""
import os
import sys

ROOTS = [
    "E:/eXample/Documents/Source/Github/Strata-3060Ti",
    "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine",
    "E:/eXample/Documents/Source/Github/Strata-3060Ti/llama-pr/tools/ui",
]


def resolve(raw):
    p = raw.replace("\\", "/")
    if os.path.isfile(p):
        return p
    for r in ROOTS:
        for cand in (os.path.join(r, p), os.path.join(r, p.replace("ui/", ""))):
            if os.path.isfile(cand):
                return os.path.normpath(cand)
    return None


def main():
    args = [a for a in sys.argv[1:] if a != "--width"]
    width = 160
    if "--width" in sys.argv[1:]:
        i = sys.argv.index("--width")
        width = int(sys.argv[i + 1])
        args = [a for a in args if a != str(width)]
    bad = 0
    for spec in args:
        if ":" not in spec:
            print("ПРОПУСК (нет номера строки): %s" % spec)
            continue
        raw, num = spec.rsplit(":", 1)
        path = resolve(raw)
        if path is None:
            print("НЕТ ФАЙЛА: %s" % spec)
            bad += 1
            continue
        try:
            a, _, b = num.partition("-")
            a = int(a)
            b = int(b) if b else a
        except ValueError:
            print("ПРОПУСК (номер не число): %s" % spec)
            continue
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
        if b > len(lines):
            print("ВНЕ ФАЙЛА: %s (%d строк)" % (spec, len(lines)))
            bad += 1
            continue
        for n in range(a, b + 1):
            print("%s:%d | %s" % (raw, n, lines[n - 1].strip()[:width]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
