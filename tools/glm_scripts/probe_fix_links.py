#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Зонд docs_fix_list.fix_links: сколько битых ссылок и на каких файлах, почему пустой список."""

import importlib.util
import os
import sys

SPEC = importlib.util.spec_from_file_location(
    "dfl", os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs_fix_list.py"))
dfl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dfl)

root = "C:/Projects/Strata-3060Ti/docs"
repo = "C:/Projects/Strata-3060Ti"
arch = os.path.join(root, "archive")
files = dfl.md_files(arch)
print("archive md files:", len(files))
target = "archive/2026-10-28_session/strata-3060ti-readme.md"
one = [f for f in files if f.replace(os.sep, "/").endswith(target)]
print("target found:", len(one), one[:1])
if one:
    text = dfl.read(one[0])
    print("text len:", len(text), "lines:", len(text.splitlines()))
    links = []
    for num, line in enumerate(text.splitlines(), 1):
        for m in dfl.LINK.finditer(line):
            links.append((num, m.group("url")))
    print("links in target:", len(links), links[:8])
rows = dfl.fix_links(root, repo)
print("fix_links rows:", len(rows))
for r in rows[:4]:
    print("  ", r["file"], r["line"], r["link"], r["status"])
