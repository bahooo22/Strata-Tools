#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Диагностика дедупа: кто именно «был бы записан» при двух носителях-копиях."""
from __future__ import annotations

import importlib
import pathlib
import sys
from collections import Counter

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
ap = importlib.import_module("inbox_autopilot")
root = ap.Root(DOCS)
entries = list(ap.iter_inbox(root))
ap.classify_entries(root, entries)
rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
for e in entries:
    ap.classify(e, rules, secs, tpcs)
adopted = ap.load_json(root.adopted, {})
dups = ap.content_dups(entries, adopted)
print("entries=%d adopted=%d dups=%d" % (len(entries), len(adopted), len(dups)))
have_files = sum(1 for v in adopted.values() if v.get("files"))
print("adopted с files=%d" % have_files)
files = Counter((e.get("_file") or "").split("\\")[-1] for e in entries)
print("носители:", dict(files))
# Сколько сегментов каждого носителя считаются дублями
by_file_dups = Counter((e.get("_file") or "").split("\\")[-1] for e in entries if e["id"] in dups)
print("дубли по носителям:", dict(by_file_dups))
# Пример: первый сегмент и его возможный дубль
seen = {}
for e in entries:
    sha = ap.content_sha(e)
    seen.setdefault(sha, []).append(e)
groups = [v for v in seen.values() if len(v) > 1]
print("групп с одинаковым телом:", len(groups))
for g in groups[:3]:
    print("  группа:", [(x["id"][:6], (x.get("_file") or "").split("\\")[-1]) for x in g],
          "body_len", len(ap.body_of(g[0], keep_thinking=False)[0]))
