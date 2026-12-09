#!/usr/bin/env python3
"""Пересъёмка битых ссылок на МОДЕЛИ в harness-дереве Страты (задача №6 плана 16.11).

Область сеанса - только модели: рассматриваются пути к `.gguf` внутри конфигов
(`config/*.json`, `gateway/config.json`, `kit/models.json`), батников (`scripts/*.bat`)
и README. Ссылки на `.exe` сборок, каталоги сборки и `.ps1`-ловушки принадлежат
сборочному сеансу, а не этому прогону, и меркой не трогаются.

Только чтение: правок не делает. Печатает находку как `файл:строка -> путь`, сводку по
уникальным путям (частота x путь) и отдельно - число отброшенных кандидатов, чтобы
карта замен строилась по фактическим строкам, а не по памяти.

    python -X utf8 harness_path_scan_2026-11-16.py -SelfTest
    python -X utf8 harness_path_scan_2026-11-16.py -Scan [-Tree КОРЕНЬ]
        [-Include ГЛОБ,...] [-Ext .gguf,...]

rc: 0 - битых ссылок нет; 1 - есть находки; 2 - проверка не состоялась
(нет дерева, ничего не читается, фильтр не поймал ни одного файла).
"""
from __future__ import annotations

import argparse
import fnmatch
import pathlib
import re
import tempfile

DEFAULT_TREE = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
DEFAULT_INCLUDE = ["config/*.json", "gateway/config.json", "kit/models.json",
                  "kit/run/*.json", "scripts/*.bat", "README*.md"]
DEFAULT_EXT = [".gguf"]

# Путь: буква диска (не внутри слова - иначе `s://host` из https:// считается диском),
# затем чередация `разделитель + сегмент`. Сегмент: символы имени Windows и пробел
# (`C:\Program Files`); кавычки, бэктик и кириллица не входят, поэтому проза вида
# `D:\Strata»` и ссылка `https://...` в находки не уходят.
SEGMENT = r"A-Za-z0-9_.\-+()@#%$&~=,\[\]:; "
PATH_RE = r"(?<![A-Za-z0-9])[A-Za-z]:(?:[\\/][" + SEGMENT + r"]*)+"
BARE = re.compile(PATH_RE)
QUOTED = re.compile(r'"([^"]{2,400})"')
VAR = re.compile(r"%[A-Za-z_][A-Za-z0-9_]*%|\$\{?[A-Za-z_]|\{\{|\$env:", re.I)
TRIM = " ,;:."
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "bin", "obj", "logs"}


def unescape(text: str) -> str:
    """JSON/батник носит пути как `C:\\\\Strata`; без раскрытия каждый путь ложен."""
    return text.replace("\\\\", "\\")


def clean(cand: str) -> str:
    m = BARE.search(cand)
    return m.group(0).rstrip(TRIM) if m else ""


def candidates(text: str) -> list[tuple[int, str]]:
    """[(строка, путь)] по одному тексту; дубликаты внутри строки схлопнуты."""
    out, seen = [], set()
    for ln, line in enumerate(unescape(text).splitlines(), 1):
        for raw in QUOTED.findall(line) + BARE.findall(line):
            p = clean(raw)
            if not p or (ln, p) in seen:
                continue
            seen.add((ln, p))
            out.append((ln, p))
    return out


def check(p: str) -> bool:
    return pathlib.Path(p.rstrip("\\/")).exists()


def scan_text(text: str, exts: list[str]) -> tuple[list, int, int]:
    """([записи], живых, отброшено-не-по-расширению)."""
    hits = live = dropped = 0
    out = []
    for ln, p in candidates(text):
        if VAR.search(p):
            dropped += 1
            continue
        if exts and not any(p.lower().endswith(e) for e in exts):
            dropped += 1
            continue
        ok = check(p)
        if ok:
            live += 1
        else:
            hits += 1
            out.append((ln, p))
    return out, live, dropped


def walk(tree: pathlib.Path, include: list[str]):
    for p in sorted(tree.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(tree).as_posix()
        if any(part.lower() in SKIP_DIRS for part in p.parts):
            continue
        if include and not any(fnmatch.fnmatch(rel, pat) for pat in include):
            continue
        yield rel, p


def report(tree: pathlib.Path, include: list[str], exts: list[str]) -> int:
    if not tree.is_dir():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет дерева {tree}")
        return 2
    files = list(walk(tree, include))
    if not files:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: под узор {include} в {tree} файлов нет")
        return 2
    missing: list[str] = []
    freq: dict[str, int] = {}
    live = dropped = 0
    for rel, f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: не читается {f}: {e}")
            return 2
        found, n_live, n_other = scan_text(text, exts)
        live += n_live
        dropped += n_other
        for ln, p in found:
            freq[p] = freq.get(p, 0) + 1
            missing.append(f"{rel}:{ln} -> {p}")
    print(f"файлов по узору: {len(files)}  ссылок живых: {live}  "
          f"вне области (не .gguf / переменная): {dropped}  битых: {len(missing)}")
    if missing:
        print("\n=== БИТЫЕ ССЫЛКИ ===")
        for m in missing:
            print(m)
        print(f"\n=== УНИКАЛЬНЫЕ БИТЫЕ ЦЕЛИ ({len(freq)}) ===")
        for p in sorted(freq, key=lambda s: (-freq[s], s)):
            print(f"{freq[p]:>3} x  {p}")
    else:
        print("\n=== битых ссылок нет ===")
    print(f"\nИТОГ: {'НАХОДКИ' if missing else 'ЧИСТО'} (битых ссылок {len(missing)})")
    return 1 if missing else 0


def selftest() -> int:
    bad = 0
    with tempfile.TemporaryDirectory(prefix="hps-") as td:
        tdp = pathlib.Path(td)
        real = tdp / "real"
        real.mkdir()
        good_file = real / "model.gguf"
        good_file.write_bytes(b"x")
        other = real / "tools"
        other.mkdir()
        good_exe = other / "strata-q36.exe"
        good_exe.write_bytes(b"x")
        ghost_dir = str(real / "gone (x86) dir")
        probe = (
            '{\n  "model": "' + str(good_file).replace("\\", "\\\\") + '",\n'
            '  "ghost": "Z:\\\\Nope\\\\missing.gguf",\n'
            '  "exe": "X:\\\\Nope\\\\missing.exe",\n'
            '  "okexe": "' + str(good_exe).replace("\\", "\\\\") + '",\n'
            '  "url": "https://huggingface.co/mradermacher/KAT-i1-GGUF/resolve/main/K.iq4_xs.gguf",\n'
            '  "dir": "' + ghost_dir.replace("\\", "\\\\") + '",\n'
            '}\n')
        cands = {p for _, p in candidates(probe)}
        f1, l1, d1 = scan_text(probe, [".gguf"])
        print(f"json: записей={len(cands)} живых={l1} битых={len(f1)} вне-области={d1}")
        for ln, p in f1:
            print(f"   :{ln} -> {p}")
        if str(good_file) not in cands:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - путь JSON с `\\\\` не раскрылся в одинарный")
            bad = 2
        if {p for _, p in f1} != {"Z:\\Nope\\missing.gguf"}:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - под фильтром .gguf нашёлся не только битый gguf")
            bad = 2
        if any("huggingface" in p for p in cands):
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - https-ссылка стала файловым путём")
            bad = 2
        f0, l0, d0 = scan_text(probe, [])
        if {p for _, p in f0} != {"Z:\\Nope\\missing.gguf", "X:\\Nope\\missing.exe", ghost_dir}:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - без фильтра набор битых целей другой")
            bad = 2
        if l0 != 2 or d0:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - без фильтра живых/отброшено не 2 и не 0")
            bad = 2

        bat = ('@echo off\r\nset M="Z:\\Nope\\missing.gguf"\r\n'
               'set T="C:\\tools\\$env:USER\\x.gguf"\r\n')
        f2, l2, d2 = scan_text(bat, [".gguf"])
        print(f"bat: живых={l2} битых={len(f2)} вне-области={d2}")
        if len(f2) != 1 or "Z:\\Nope" not in f2[0][1]:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - битый gguf из батника не пойман")
            bad = 2
        if d2 != 1 or l2 != 0:
            print("САМОТЕСТ: НЕ СОСТОЯЛСЯ - путь с `$env:` не отброшен (ждали dropped=1, live=0)")
            bad = 2

        tree = tdp / "harness"
        (tree / "config").mkdir(parents=True)
        (tree / "scripts").mkdir(parents=True)
        (tree / "logs").mkdir(parents=True)
        (tree / "config" / "a.json").write_text(
            '{"model": "' + str(good_file).replace("\\", "\\\\") + '"}', encoding="utf-8")
        (tree / "config" / "b.json").write_text(
            '{"model": "Z:\\\\Nope\\\\gone.gguf"}', encoding="utf-8")
        (tree / "scripts" / "c.bat").write_text('set M=Z:\\Nope\\gone2.gguf\r\n', encoding="utf-8")
        (tree / "logs" / "d.md").write_text('см. Z:\\Nope\\in-logs.gguf\r\n', encoding="utf-8")
        rc = report(tree, DEFAULT_INCLUDE, [".gguf"])
        if rc != 1:
            print(f"САМОТЕСТ: НЕ СОСТОЯЛСЯ - прогон по дереву дал rc={rc}, ждали 1")
            bad = 2
        if bad == 0:
            print("САМОТЕСТ: OK")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-Scan", dest="scan", action="store_true")
    ap.add_argument("-SelfTest", dest="selftest", action="store_true")
    ap.add_argument("-Tree", dest="tree", default=str(DEFAULT_TREE))
    ap.add_argument("-Include", dest="include", default=",".join(DEFAULT_INCLUDE))
    ap.add_argument("-Ext", dest="ext", default=",".join(DEFAULT_EXT))
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    inc = [x.strip() for x in a.include.split(",") if x.strip()]
    exts = [x.strip().lower() for x in a.ext.split(",") if x.strip()]
    return report(pathlib.Path(a.tree), inc, exts)


if __name__ == "__main__":
    raise SystemExit(main())
