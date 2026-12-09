#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Аудит апстрим-синка: что изменилось сверху и цепляет ли это наши файлы.

Для репозитория считает:
  ahead — коммиты апстрима, которых нет в локальной ветке;
  наши файлы — diff от merge-base до локальной ветки;
  пересечение — файлы, затронутые и сверху, и нами (корзина «цепляет наш код»);
  по каждому пересечённому файлу — коммиты апстрима;
  топ путей апстрима по частоте (карта подсистем).
Печатает готовые списки для отчёта `docs/upstream/2026-11-11-sync-audit.md`.

Запуск: python -X utf8 upstream_sync_audit_2026-11-11.py РЕПО ЛОКАЛЬНАЯ_ВЕТКА АПСТРИМ
Коды: 0 данные сняты, 2 репозиторий/ref не читаются.
"""
from __future__ import annotations

import collections
import pathlib
import subprocess
import sys


def git(repo: pathlib.Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError("git %s: rc=%d %s" % (" ".join(args), proc.returncode,
                                                 (proc.stderr or "").strip()[:200]))
    return proc.stdout


def main(argv) -> int:
    if len(argv) < 4:
        print("usage: upstream_sync_audit_2026-11-11.py REPO UPSTREAM LOCAL [LOCAL...]")
        return 2
    repo = pathlib.Path(argv[1])
    upstream, locals_ = argv[2], argv[3:]
    try:
        ours = set()
        up_union = set()
        base_all = []
        for ref in locals_:
            base = git(repo, "merge-base", ref, upstream).strip()
            base_all.append((ref, base))
            ours |= {x for x in git(repo, "diff", "--name-only",
                                    "%s..%s" % (base, ref)).splitlines() if x}
            up_union |= {x for x in git(repo, "diff", "--name-only",
                                        "%s..%s" % (base, upstream)).splitlines() if x}
        # Для карты апстрима берём самый старый base из наших веток: так в отчёт попадут все
        # коммиты, которые эти ветки ещё не видели, а не только свежие.
        base = sorted((b for _r, b in base_all), key=lambda b: -int(
            git(repo, "rev-list", "--count", "%s..HEAD" % b).strip() or 0))[0]
        ahead = git(repo, "log", "--oneline", "--no-decorate", "%s..%s" % (base, upstream))
        up_files = git(repo, "diff", "--name-only", "%s..%s" % (base, upstream))
    except RuntimeError as exc:
        print("ПРОВАЛ МЕРЫ: %s" % exc)
        return 2
    ups = {x for x in up_files.splitlines() if x}
    commits = [x for x in ahead.splitlines() if x]
    print("репозиторий %s; апстрим %s; наши ветки: %s" % (repo, upstream, ", ".join(locals_)))
    for ref, base in base_all:
        print("  %s: base %s" % (ref, base[:12]))
    print("коммитов апстрима после самого старого base: %d; файлов апстрима: %d; наших файлов: %d"
          % (len(commits), len(ups), len(ours)))
    hit = sorted(ours & ups)
    print("пересечение (наш код затронут сверху): %d" % len(hit))
    for f in hit:
        lines = git(repo, "log", "--oneline", "--no-decorate", "%s..%s" % (base, upstream),
                    "--", f).splitlines()
        print("  %s: %d коммитов" % (f, len(lines)))
        for ln in lines[:8]:
            print("     %s" % ln)
        if len(lines) > 8:
            print("     … ещё %d" % (len(lines) - 8))
    top = collections.Counter()
    for f in ups:
        parts = f.split("/")
        key = "/".join(parts[:3]) if len(parts) > 2 else f
        top[key] += 1
    print("топ путей апстрима (подсистема: файлов):")
    for key, n in top.most_common(25):
        print("  %-48s %d" % (key, n))
    ggml_ups = sorted(f for f in ups if f.startswith("ggml/"))
    ggml_ours = sorted(f for f in ours if f.startswith("ggml/"))
    ggml_hit = sorted(set(ggml_ups) & set(ggml_ours))
    print("ggml-поддерево: сверху файлов %d, у нас %d, пересечение %d"
          % (len(ggml_ups), len(ggml_ours), len(ggml_hit)))
    for f in ggml_hit:
        print("  ggml пересечение: %s" % f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
