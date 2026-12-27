#!/usr/bin/env python3
"""Приёмка чистого переноса: нормализованный конкат фрагментов равен исходнику.

Вызов:  python refactor_text_equiv.py <исходник> <фрагменты...> [--unordered]
Вердикт: EQUIV OK (0 diffs) при полном совпадении нормализованных строк, иначе EQUIV FAIL (k diffs).

Нормализация (применяется к обеим сторонам одинаково):
  - пустые строки;
  - "#include ..." и "#pragma once";
  - шапка файла: начальный блок комментариев до первой строки кода (--keep-headers отключает);
  - строки-обёртки namespace (содержат слово namespace);
  - одиночные "}": режим --lone-braces namespace (по умолчанию) выбрасывает только ПОСЛЕДНИЕ
    N одиночных "}", где N — число namespace-обёрток в этом документе; внутренние скобки
    сохраняются, поэтому пропущенная или лишняя скоба тела остаётся видимой.
    all — выбрасывать все одиночные "}", none — не выбрасывать ни одной.

Ограничение меры: структура скобок тела проверяется компилятором и парити-гейтом, а не этим
скриптом; здесь ловятся потерянные и продублированные строки кода.

Код выхода: 0 — совпадение, 1 — расхождения, 2 — ошибка входа (нет файла, пустой вход).
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from collections import Counter
from pathlib import Path

INCLUDE_RE = re.compile(r"^\s*#\s*include\b")
PRAGMA_RE = re.compile(r"^\s*#\s*pragma\s+once\b")
NAMESPACE_RE = re.compile(r"\bnamespace\b")
NAMESPACE_OPEN_RE = re.compile(r"^\s*(?:namespace\s+[\w:]+\s*)?\{")
LONE_CLOSE_RE = re.compile(r"^\s*\}\s*(?://.*)?$")
BLANK_RE = re.compile(r"^\s*$")


def read_lines(path: Path) -> list[str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw.decode("utf-8-sig")
    else:
        text = raw.decode("utf-8", errors="replace")
    return text.splitlines()


def strip_header_block(lines: list[str]) -> int:
    """Возвращает число строк шапки: начальный блок комментариев до первого строки кода."""
    n = 0
    for line in lines:
        if BLANK_RE.match(line):
            n += 1
            continue
        if line.lstrip().startswith("//"):
            n += 1
            continue
        break
    return n


def normalize(lines: list[str], lone_braces: str, drop_headers: bool = True) -> list[tuple[int, str]]:
    """Возвращает [(номер строки в исходном файле, нормализованный текст), ...]."""
    start = strip_header_block(lines) if drop_headers else 0
    kept: list[tuple[int, str]] = []
    close_positions: list[int] = []
    n_namespace_open = 0
    for idx, line in enumerate(lines[start:], start=start + 1):
        if BLANK_RE.match(line):
            continue
        if INCLUDE_RE.match(line) or PRAGMA_RE.match(line):
            continue
        if NAMESPACE_RE.search(line):
            if NAMESPACE_OPEN_RE.match(line):
                n_namespace_open += 1
            continue
        if LONE_CLOSE_RE.match(line):
            close_positions.append(idx)
            continue
        kept.append((idx, line.rstrip()))

    if lone_braces in ("all", "none"):
        if lone_braces == "none":
            kept.extend((idx, "}") for idx in close_positions)
            kept.sort(key=lambda t: t[0])
        return kept

    drop_last = min(n_namespace_open, len(close_positions))
    if drop_last == 0:
        keep = close_positions
    else:
        keep = close_positions[:-drop_last]
    if keep:
        kept.extend((idx, "}") for idx in keep)
        kept.sort(key=lambda t: t[0])
    return kept


def report_diffs(src_label: str, src_norm, frag_label: str, frag_norm) -> int:
    src_texts = [t for _, t in src_norm]
    frag_texts = [t for _, t in frag_norm]
    sm = difflib.SequenceMatcher(a=src_texts, b=frag_texts, autojunk=False)
    diffs = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        diffs += 1
        src_lo = src_norm[i1][0] if i1 < len(src_norm) else "?"
        src_hi = src_norm[i2 - 1][0] if i2 > i1 else "?"
        frag_lo = frag_norm[j1][0] if j1 < len(frag_norm) else "?"
        frag_hi = frag_norm[j2 - 1][0] if j2 > j1 else "?"
        print(f"DIFF #{diffs} [{tag}] {src_label}:{src_lo}..{src_hi} vs {frag_label}:{frag_lo}..{frag_hi}")
        for i in range(i1, min(i2, i1 + 5)):
            print(f"  - {src_label} {src_norm[i][0]:5d} | {src_texts[i]}")
        if i2 - i1 > 5:
            print(f"  - ... ещё {i2 - i1 - 5} строк источника")
        for j in range(j1, min(j2, j1 + 5)):
            print(f"  + {frag_label} {frag_norm[j][0]:5d} | {frag_texts[j]}")
        if j2 - j1 > 5:
            print(f"  + ... ещё {j2 - j1 - 5} строк фрагмента")
    return diffs


def multiset_compare(src_label: str, src_norm, frag_label: str, frag_norm) -> int:
    src_counts = Counter(t for _, t in src_norm)
    frag_counts = Counter(t for _, t in frag_norm)
    diffs = 0
    for text, count in sorted((src_counts - frag_counts).items()):
        diffs += 1
        print(f"DIFF #{diffs} [missing in {frag_label}] x{count}: {text}")
    for text, count in sorted((frag_counts - src_counts).items()):
        diffs += 1
        print(f"DIFF #{diffs} [extra in {frag_label}] x{count}: {text}")
    return diffs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Приёмка чистого переноса текста")
    ap.add_argument("source", help="исходный файл (до переноса)")
    ap.add_argument("fragments", nargs="+", help="фрагменты после переноса, в порядке исходника")
    ap.add_argument("--unordered", action="store_true",
                    help="сравнивать мультимножества строк, а не последовательность")
    ap.add_argument("--lone-braces", choices=("namespace", "all", "none"), default="namespace",
                    help="режим выброса одиночных '}' (по умолчанию namespace)")
    ap.add_argument("--keep-headers", action="store_true",
                    help="не выбрасывать начальный блок комментариев (шапку файла)")
    ap.add_argument("--per-fragment", action="store_true",
                    help="включить поштучное сравнение каждого фрагмента с целым исходником в вердикт")
    ap.add_argument("--max-diffs", type=int, default=20, help="порог печати расхождений (0 = все)")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    src_path = Path(args.source)
    if not src_path.is_file():
        print(f"ERROR: исходник не найден: {src_path}")
        return 2
    frag_paths = [Path(p) for p in args.fragments]
    missing = [p for p in frag_paths if not p.is_file()]
    if missing:
        for p in missing:
            print(f"ERROR: фрагмент не найден: {p}")
        return 2

    drop_hdr = not args.keep_headers
    src_lines = read_lines(src_path)
    src_norm = normalize(src_lines, args.lone_braces, drop_hdr)
    if not src_norm:
        print("ERROR: исходник пуст после нормализации")
        return 2

    print(f"SOURCE {src_path}: {len(src_lines)} строк всего, {len(src_norm)} после нормализации")
    total_diffs = 0
    for frag_path in frag_paths:
        frag_lines = read_lines(frag_path)
        frag_norm = normalize(frag_lines, args.lone_braces, drop_hdr)
        print(f"FRAGMENT {frag_path}: {len(frag_lines)} строк всего, {len(frag_norm)} после нормализации")
        if args.per_fragment:
            if args.unordered:
                diffs = multiset_compare(src_path.name, src_norm, frag_path.name, frag_norm)
            else:
                diffs = report_diffs(src_path.name, src_norm, frag_path.name, frag_norm)
            if args.max_diffs and diffs > args.max_diffs:
                print(f"... обрезано: показано {args.max_diffs} из {diffs} расхождений")
            total_diffs += diffs

    if not args.unordered:
        concat_norm: list[tuple[int, str]] = []
        for frag_path in frag_paths:
            concat_norm.extend(normalize(read_lines(frag_path), args.lone_braces, drop_hdr))
        concat_diffs = report_diffs(src_path.name, src_norm, "<concat>", concat_norm)
        print(f"CONCAT: {len(concat_norm)} строк, расхождений {concat_diffs}")
        total_diffs += concat_diffs
    elif args.unordered:
        concat_norm: list[tuple[int, str]] = []
        for frag_path in frag_paths:
            concat_norm.extend(normalize(read_lines(frag_path), args.lone_braces, drop_hdr))
        concat_diffs = multiset_compare(src_path.name, src_norm, "<concat>", concat_norm)
        print(f"CONCAT: {len(concat_norm)} строк, расхождений {concat_diffs}")
        total_diffs += concat_diffs

    if total_diffs == 0:
        print("EQUIV OK (0 diffs)")
        return 0
    print(f"EQUIV FAIL ({total_diffs} diffs)")
    return 1


if __name__ == "__main__":
    sys.exit(main())