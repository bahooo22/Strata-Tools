#!/usr/bin/env python3
"""Сверка ссылок «файл:строка» из отчётов с реальным деревом.

Проверяет механически: путь существует; номер строки внутри файла; для каждого
«якорь» печатает саму строку, чтобы человек сверил смысл. Смысл машина не проверяет.

Запуск:  python check_anchors.py <отчёт.md> [<отчёт2.md> ...] [--roots Р1 Р2] [--show]
   --show — печатать содержимое каждой проверенной строки (для вычитки),
   иначе только счётчики и список проблем.
rc=1 если есть битые пути или выходящие за файл номера.
"""
import argparse
import os
import re
import sys

LINK = re.compile(r"([A-Za-z0-9_./\\-]+\.(?:cu|cpp|hpp|cuh|cxx|hh|py|md|txt|ninja|cmake|bat|json|js|mjs|css|ts|svelte|html|tsx|reg|sh))(?::(?:(\d+)(?:-(\d+))?|:\s*(\d+)))")
# относительные пути движка и llama.cpp разрешаем от корня Strata
TOKENS = ("src/", "include/", "ggml/", "docs/", "tools/", "CMakeLists.txt", "setup.py", "third_party/", "apps/")
# ярлыки, которыми пользуемся в отчётах: gw/ = harness/gateway, web/ = webui Страты, ui/ = webui llama.cpp
SHORTCUTS = (("gw/", "harness/gateway/"), ("web/", "engine/serve/web/"), ("ui/", "llama-pr/tools/ui/"))


def expand(raw):
    p = raw.replace("\\", "/")
    for short, full in SHORTCUTS:
        if p.startswith(short):
            return full + p[len(short):]
    return p


INDEX = {}
SEEN = set()


def build_index(roots):
    """Один обход корней: basename -> список полных путей.

    Без кэша проверка каждого якоря обходила бы всё дерево (включая build-*), и мерка
    на 100+ ссылок не успевала закончиться. Корни могут пересекаться (harness и
    harness/gateway), поэтому путь добавляем только впервые: иначе один и тот же файл
    выглядит как два кандидата, и мерка кричит «имя неоднозначно» на однозначный якорь.
    """
    if INDEX:
        return
    for r in roots:
        for dirpath, dirs, files in os.walk(r):
            dirs[:] = [d for d in dirs if d not in ("build", "build-trace", "build-master",
                                                    "__pycache__", "node_modules", ".git", "dist")]
            for f in files:
                cand = os.path.normpath(os.path.join(dirpath, f)).replace("\\", "/")
                if cand in SEEN:
                    continue
                SEEN.add(cand)
                INDEX.setdefault(f, []).append(cand)


def resolve_full(raw, roots):
    """Точное разрешение по суффиксу пути: web/app.css -> engine/serve/web/app.css.

    Нужно потому, что в дереве лежат одноимённые файлы разных фронтов
    (engine/serve/web/index.html и harness/gateway/web/index.html), а обход по имени
    выбирает первый встреченный и молча проверяет не тот файл.
    """
    p = expand(raw)
    build_index(roots)
    return [c for c in INDEX.get(os.path.basename(p), []) if c.endswith("/" + p)]


def resolve(raw, roots):
    p = expand(raw)
    for r in roots:
        cand = os.path.normpath(os.path.join(r, p))
        if os.path.isfile(cand):
            return cand
    if os.path.isfile(p):
        return os.path.normpath(p)
    full = resolve_full(raw, roots)
    if len(full) == 1:
        return full[0]
    if len(full) > 1:
        return None
    build_index(roots)
    hits = INDEX.get(os.path.basename(p), [])
    if len(hits) == 1:
        return hits[0]
    return None


def line_of(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f, 1):
                if i == n:
                    return line.rstrip("\n")
    except OSError:
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reports", nargs="+")
    ap.add_argument("--roots", nargs="*", default=[])
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    roots = list(a.roots)
    if not roots:
        base = "E:/eXample/Documents/Source/Github/Strata-3060Ti"
        roots = [os.path.join(base, "engine"), os.path.join(base, "llama.cpp"),
                 os.path.join(base, "llama-master"), base]
    problems = []
    total = 0
    checked = set()
    for rep in a.reports:
        text = open(rep, encoding="utf-8", errors="replace").read()
        for m in LINK.finditer(text):
            raw, n = m.group(1), m.group(2) or m.group(4)
            total += 1
            key = (raw, n)
            if key in checked:
                continue
            checked.add(key)
            path = resolve(raw, roots)
            if path is None:
                amb = resolve_full(raw, roots)
                if len(amb) > 1:
                    problems.append("%s: имя %s неоднозначно (%d файла), уточнить путь"
                                    % (rep.split("/")[-1], raw, len(amb)))
                else:
                    problems.append("%s: путь не найден (%s)" % (rep.split("/")[-1], raw))
                continue
            if n is None:
                continue
            n = int(n)
            lines = sum(1 for _ in open(path, encoding="utf-8", errors="replace"))
            if n > lines:
                problems.append("%s: %s:%d -> %s, а в файле %d строк"
                                % (rep.split("/")[-1], raw, n, path, lines))
                continue
            if a.show:
                print("%s:%d | %s" % (raw, n, (line_of(path, n) or "")[:150]))
    print("ссылок: %d, уникальных якорей: %d, проблем: %d" % (total, len(checked), len(problems)))
    for p in problems:
        print("  ПРОБЛЕМА:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
