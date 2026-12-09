import difflib
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

DOCS = r"C:/Projects/Strata-3060Ti/tmp/docs-article-tags/docs"
CSS = os.path.join(DOCS, "style.css")
BEFORE = os.path.expanduser(r"E:/tmp/s21_before_style.css")
PARENT = r"C:/Projects/Strata-3060Ti/docs/style.css"  # копия уже с патчем #80, не родитель

src = open(CSS, encoding="utf-8").read()
lines = src.split("\n")

print("=== 1. структура CSS")
print("баланс {/}:", src.count("{") - src.count("}"), "| строк:", len(lines), "| байт:", os.path.getsize(CSS))

# Правильный разбор поуровнево: какие объявления transition лежат вне media-блоков.
depth = 0
in_media = set()
global_transitions = []
media_blocks = []
for i, line in enumerate(lines, 1):
    opened = line.count("{")
    closed = line.count("}")
    is_media = "@media" in line
    if is_media and opened:
        media_blocks.append((i, line.strip()[:70]))
    if depth == 0 and "transition" in line and not is_media:
        global_transitions.append((i, line.strip()[:110]))
    depth += opened - closed
print("медиа-блоков верхнего уровня:", len(media_blocks))
for b in media_blocks:
    print("   ", b[0], b[1])
print("объявления transition ГЛОБАЛЬНО (вне @media):")
for g in global_transitions:
    print("   ", g[0], g[1])

print("=== 2. целевые проверки")
m = re.search(r"^\.list \{([^}]*)\}", src, re.M)
print(".list содержит minmax(0, 1fr):", "minmax(0, 1fr)" in (m.group(1) if m else ""))
print(".list целиком:", m.group(0) if m else "НЕ НАЙДЕН")
row = [l for l in lines if re.match(r"^\.chart-point, \.chart-legend, \.chart-line", l)]
print("глобальная строка chart-селекторов:", row)
nb = re.search(r"@media \(prefers-reduced-motion: no-preference\) \{\n((?:  .*\n)+)\}", src)
blocks = re.findall(r"@media \(prefers-reduced-motion: no-preference\) \{\n((?:  .*\n)+)\}", src)
print("блоков no-preference:", len(blocks))
for bi, blk in enumerate(blocks, 1):
    for ln in blk.rstrip("\n").split("\n"):
        print("   блок %d:%s" % (bi, ln))
print("chart-селектор с transition глобально:", any("chart" in l for _, l in global_transitions))
print("cursor: pointer сохранён у chart-строки:", row and "cursor: pointer" in row[0])
for need in [".viewer-tags {", ".viewer-tag {"]:
    print("тестовый якорь %r на месте:" % need, need in src)

print("=== 3. diff против снимка до правки")
if os.path.exists(BEFORE):
    old = open(BEFORE, encoding="utf-8").read().split("\n")
    diff = list(difflib.unified_diff(old, lines, lineterm=""))
    add = sum(1 for x in diff if x.startswith("+") and not x.startswith("+++"))
    dele = sum(1 for x in diff if x.startswith("-") and not x.startswith("---"))
    print("строк +%d/-%d" % (add, dele))
    for x in diff:
        if x.startswith(("+", "-", "@")) and not x.startswith(("+++", "---")):
            print("   ", x[:130])
    same_crlf = all(("\r" in a) == ("\r" in b) for a, b in zip(old, lines))
    print("окончания строк не менялись:", same_crlf, "| CR в файле:", src.count("\r"))
else:
    print("снимок до правки отсутствует - мерка не проведена")
