#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точная разбивка adopt(apply=False): какие сегменты и из какого носителя были бы записаны."""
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
adopted = ap.load_json(root.adopted, {})
dups = ap.content_dups(entries, adopted)
print("entries=%d dups=%d" % (len(entries), len(dups)))
written, skipped, conflicts, log = ap.adopt(root, entries, "diag", apply=False)
print("written=%d skipped=%d conflicts=%d" % (written, skipped, conflicts))
by_file = Counter()
for e in entries:
    if not e.get("section") or e["id"] in dups:
        continue
    body, _ = ap.body_of(e, keep_thinking=True if False else None)
    pair = ap.split_bilingual(e, body)
    parts = ([("en", pair[0], ""), ("ru", pair[1], ".ru")] if pair else [("x", body, "")])
    for _pl, pb, sfx in parts:
        path = ap.target_path(root, e, e["section"], sfx)
        marker = "%s id=%s" % (ap.MARK, e["id"])
        if path.exists() and marker in path.read_text(encoding="utf-8", errors="replace")[:4000]:
            text = ap.render_doc(e, e["section"], pb, _pl, part=_pl)
            sha = ap.sha1_bytes(text.encode("utf-8"))
            rec = adopted.get(e["id"])
            if rec and rec["files"].get(str(path)) != sha:
                by_file[(e.get("_file") or "").split("\\")[-1]] += 1
print("обновления по носителям:", dict(by_file))
