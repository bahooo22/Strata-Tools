#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Печать того, что реально лежит в носителях мер комплекта, без ручного переписывания чисел.

Отчёт §4.3 обязан называть секунды компиляции, линковки, байты бинарников и доказанные архитектуры
ровно теми, что сняты build_kit.ps1. Разносить их по тексту глазами - способ однажды напечатать
цифру прежнего прогона; здесь же источник чисел один: json на диске, и он же печатает verdict.

Запуск: python -X utf8 kit322_measures_summary_2026-11-11.py [каталог ...]
Без аргументов - оба текущих носителя (strata cold3, llama sync3) плюс сводный каталог мер;
отсутствия любого из них - rc=2, а не напечатанные цифры прежнего прогона.
Коды: 0 хотя бы один носитель напечатан, 2 ни одного входа или не найден носитель по умолчанию.
"""
from __future__ import annotations

import json
import pathlib
import sys

R = pathlib.Path(r"C:/Projects/Strata-3060Ti")
DEFAULTS = [
    ("strata cold3", R / "dist/gpu-infer-kit-strata-cold3"),
    ("llama sync3", R / "dist/gpu-infer-kit-llama-sync3"),
    ("сводный каталог мер", R / "dist/gpu-infer-kit-measures"),
]


def load(p: pathlib.Path):
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def secs(v):
    if isinstance(v, (int, float)):
        return "%.1f с" % v
    return str(v)


def show_bm(label: str, d: dict) -> None:
    print("  build-measure [%s]: archs=%s portable=%s result=%r started=%s ggml_dir=%s"
          % (label, ",".join(d.get("archs", [])), d.get("portable"),
             d.get("result"), d.get("started"), d.get("ggml_dir")))
    for name, e in (d.get("engines") or {}).items():
        print("   движок %s: rc=%s/%s  configure=%s с  build=%s с (%s)  компиляций=%s линковок=%s "
              "лог=%s байт"
              % (name, e.get("configure_rc"), e.get("build_rc"), e.get("configure_s"),
                 e.get("build_s"), e.get("build_kind"), e.get("build_compiles"),
                 e.get("build_links"), e.get("build_log_bytes")))
        print("      source=%s\n      build_dir=%s" % (e.get("source"), e.get("build_dir")))
    ap = (d.get("arch_probe") or {})
    for name, p in ap.items():
        t = p.get("totals_s") or {}
        print("   arch-probe [%s]: тяжёлых файлов %d, сумма по архитектурам: %s"
              % (name, len(p.get("units", [])),
                 "  ".join("%s=%s с" % (k, t[k]) for k in sorted(t))))
        for u in (p.get("units") or [])[:3]:
            print("      %-24s arch=%s %6s с  rc=%s  src=%s байт"
                  % (u.get("file"), u.get("arch"), u.get("seconds"), u.get("rc"),
                     u.get("src_bytes")))
    for b in (d.get("binaries") or []):
        print("   бинарник %-12s %12s байт  carries_cuda=%s  cubin=%s"
              % (b.get("name"), b.get("bytes"), b.get("carries_cuda"), b.get("cubin_files")))


def show_elf(label: str, d: dict) -> None:
    print("  elf-proof [%s]: want=%s cuobjdump=%s"
          % (label, ",".join(d.get("want_archs", [])), d.get("cuobjdump")))
    for b in d.get("binaries", []):
        prov = b.get("proven_by") or {}
        print("   %-12s %12d байт  carries_cuda=%s  elf=%s ptx=%s  доказано=%s"
              % (b.get("label"), b.get("bytes", 0), b.get("carries_cuda"),
                 b.get("elf_entries"), b.get("ptx_entries"),
                 " ".join("%s<-%s" % kv for kv in sorted(prov.items()))))
        if b.get("cubin_per_arch"):
            print("      cubin по архитектурам: %s" % b["cubin_per_arch"])
        print("      path: %s" % b.get("path"))


def show_deps(d: dict) -> None:
    print("  runtime-deps: бинарников %d, cuda_runtime %d файла / %d байт, missing=%s"
          % (len(d.get("binaries", [])), len(d.get("cuda_runtime_to_copy", [])),
             d.get("cuda_runtime_to_copy_bytes", 0), d.get("missing") or "нет"))
    for b in d.get("binaries", []):
        print("   %-16s %12d  cuda=%d msvc=%d adjacent=%d other=%d"
              % (b.get("binary"), b.get("bytes", 0), len(b.get("cuda", [])),
                 len(b.get("msvc", [])), len(b.get("adjacent", [])), len(b.get("other", []))))


def show_weight(d: dict) -> None:
    print("  kit-weight:", json.dumps(d, ensure_ascii=False)[:600])


def one(label: str, d: pathlib.Path) -> int:
    print("=== %s: %s" % (label, d))
    if not d.is_dir():
        print("   каталога нет")
        return 0
    got = 0
    for cand, kind in ((d / "build-measure.partial.json", "bm"), (d / "build-measure.json", "bm"),
                       (d / "elf-proof.partial.json", "elf"), (d / "elf-proof.json", "elf"),
                       (d / "runtime-deps.json", "deps"), (d / "kit-weight.json", "weight")):
        j = load(cand)
        if j is None:
            continue
        got += 1
        tag = cand.name.replace(".partial", "")
        if kind == "bm":
            show_bm(tag, j)
        elif kind == "elf":
            show_elf(tag, j)
        elif kind == "deps":
            show_deps(j)
        else:
            show_weight(j)
    if not got:
        print("   мер нет - прогон не завершился или каталог выбран неверно")
    return got


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    targets = [(p, pathlib.Path(p)) for p in sys.argv[1:]] or DEFAULTS
    if not sys.argv[1:]:
        # Прежний вывод «каталога нет» с rc=0 и есть ложная зелёность: сводка печатала то, что
        # осталось от прошлых прогонов, и имя носителя в ней значилось как факт. Теперь имя
        # носителя - проверка, а не подпись: нет каталога - нет и сводки.
        for label, path in DEFAULTS:
            if not path.is_dir():
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: носитель %s не найден (%s)" % (label, path))
                return 2
    total = 0
    for label, d in targets:
        total += one(label, d)
    if not total:
        print("ИТОГ: ни одной меры не напечатано - проверка не состоялась")
        return 2
    print("ИТОГ: файлов мер напечатано %d" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
