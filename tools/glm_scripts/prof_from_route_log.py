#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""prof_from_route_log.py — собрать offline-профиль экспертов nemotron из STRATA_NEMOTRON_ROUTE_LOG.

ROUTE_LOG: одна строка "layer ex ex ex ex ex ex" на каждый decode-MoE-слой (см. gpu/decode.cu).
Выход: строки "layer expert count" (по убыванию count) — вход STRATA_NEMOTRON_EXPERT_PROFILE.

Usage: python -X utf8 prof_from_route_log.py ROUTE_LOG [OUT_PROFILE] [--top N]
"""
import argparse
import collections
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("out", nargs="?", default="")
    ap.add_argument("--top", type=int, default=0, help="оставить только top-N пар (0 = все)")
    a = ap.parse_args()
    cnt = collections.Counter()
    lines = 0
    with open(a.log, "r", encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            p = ln.split()
            if len(p) < 2:
                continue
            try:
                layer = int(p[0])
            except ValueError:
                continue
            for s in p[1:]:
                cnt[(layer, int(s))] += 1
            lines += 1
    ordered = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
    if a.top > 0:
        ordered = ordered[:a.top]
    out = "\n".join("%d %d %d" % (layer, ex, c) for (layer, ex), c in ordered) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(out)
    print("route lines=%d pairs=%d top=%d -> %s" % (lines, len(cnt), len(ordered), a.out or "(stdout)"))
    if not a.out:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
