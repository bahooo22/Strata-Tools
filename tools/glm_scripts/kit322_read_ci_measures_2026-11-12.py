#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Мера: что лежат в себе файлы доказательств CI-верного прогона.

Читает build-measure.partial.json, elf-proof.partial.json и markers-strata.json из scratch-выхода
и печатает ровно те поля, которые идут в тело коммита; плюс проверка, что маркерный отчёт читается
как UTF-8 (в консоли строки patch_markers.py могли отобразиться знаками вопроса).
"""
import json
import sys

OUT = r"C:\tmp\kit-ci-dry\kit"


def load(name):
    p = OUT + "\\" + name
    with open(p, "rb") as f:
        raw = f.read()
    print(f"{name}: {len(raw)} Б")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as e:
        print(f"  ИТОГ: файл не является UTF-8 - {e}")
        return None
    return json.loads(raw.decode("utf-8"))


def main():
    m = load("build-measure.partial.json")
    if m is None:
        return 2
    eng = m.get("engines", {})
    print(f"  движков: {list(eng)}")
    for n, e in eng.items():
        print(f"  {n}: commit={e.get('commit')} branch={e.get('branch')} "
              f"dirty={e.get('dirty_paths')} configure_s={e.get('configure_s')} "
              f"build_s={e.get('build_s')} compiles={e.get('build_compiles')} "
              f"links={e.get('build_links')} log_bytes={e.get('build_log_bytes')} "
              f"kind={e.get('build_kind')!r} cuda={m.get('cuda')} archs={m.get('archs')}")
    p = load("elf-proof.partial.json")
    if p is None:
        return 2
    print(f"  want_archs={p.get('want_archs')}")
    for b in p.get("binaries", []):
        print(f"  {b.get('label')}: bytes={b.get('bytes')} carries_cuda={b.get('carries_cuda')} "
              f"cubin={b.get('cubin_archs')} ptx={b.get('ptx_archs')} proven_by={b.get('tool')}")
    k = load("markers-strata.json")
    if k is None:
        return 2
    print(f"  верхние ключи: {list(k)}")
    for b in k.get("bins", k.get("binaries", [])):
        print(f"  носитель {b.get('path','?')}: искано={b.get('markers_total')} "
              f"найдено={b.get('found')} отсутствующих={b.get('missing')} "
              f"байтово={b.get('byte_verified')}")
    print(f"  ИТОГ отчёта: rc-поле={k.get('rc')} итог={k.get('verdict', k.get('summary'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
