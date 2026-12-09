#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""§2.5, волна 4: пять новых вариантов одним прогоном (корпус и боевой код не меняются).

  1. санитизация темы: консольная вставка (PS ...>, ready: http) не решает раздел;
  2. якоря scripts: автоматика, парсер, inbox_autopilot, pytest/unittest, selftest;
  3. якоря upstream: llama.cpp, tools/server, llama-server;
  4. соседская коррекция: воздержавшийся сегмент берёт раздел, если 3 из 4 соседей по
     экспорту согласны (тема дрейфует медленнее, чем сегменты);
  5. голос начала сегмента (`head`): при неразделённой плотности решает отделённый лидер начала;
  6. комбинация 2+3+5.

Мерка — labelcheck на корпусе 40, боевой код не правится.
Запуск: python -X utf8 experiment_wave4_2026-11-11.py
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys
from collections import Counter

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS))
sys.path.insert(0, str(HERE))
CORPUS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")
WORK = {"measurements", "issues", "upstream", "research", "reports", "scripts", "harness"}


def classify_all(ap):
    root = ap.Root(DOCS)
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs)
        by_id[e["id"]] = e
    return entries, by_id


def neighbour_fix(entries, by_id):
    ordered = sorted(entries, key=lambda e: (e.get("_file") or "", e.get("start") or 0))
    for i, e in enumerate(ordered):
        if e["section"] != ap_imported():
            continue
        votes = Counter()
        for j in (i - 2, i - 1, i + 1, i + 2):
            if 0 <= j < len(ordered) and ordered[j].get("_file") == e.get("_file"):
                s = ordered[j]["section"]
                if s in WORK:
                    votes[s] += 1
        if votes:
            sec, n = votes.most_common(1)[0]
            if n >= 3:
                e["section"] = sec
                e["confidence"] = 0.7
                e.setdefault("trace", []).append("соседская коррекция: %s у %d из 4 соседей" % (sec, n))


def ap_imported():
    return "imported"


def run(label, mutate=None, post=None):
    ap = importlib.reload(importlib.import_module("ap_exp4"))
    if mutate:
        mutate(ap)
    entries, by_id = classify_all(ap)
    if post:
        post(entries, by_id)
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    sec_ok = tag_sum = n = 0
    misses = []
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        n += 1
        sec_ok += 1 if e["section"] == c.get("section") else 0
        want, got = set(c.get("tags") or []), set(e["tags"])
        if not want and not got:
            f1 = 1.0
        elif not want or not got:
            f1 = 0.0
        else:
            f1 = 2.0 * len(want & got) / (len(want) + len(got))
        tag_sum += f1
        if e["section"] != c.get("section"):
            misses.append("%s:%s->%s" % ((c.get("id") or "")[:6], c.get("section"), e["section"]))
    print("%-28s section %5.1f %%  tags %5.1f %%  промахи: %s"
          % (label, 100.0 * sec_ok / n, 100.0 * tag_sum / n, " ".join(misses)))
    return sec_ok / n, tag_sum / n


def san_topic(ap):
    ap.SANITIZE_TOPIC = True


def head_vote(ap):
    ap.HEAD_VOTE = True


def add_scripts(ap):
    ap.FEATURES = list(ap.FEATURES) + [
        ("scripts", 1.5, ("автоматика", "inbox_autopilot", "парсер", "pytest", "unittest",
                          "conftest", "selftest", "регресс-тест"), "автоматика и тесты", "якорь")]


def add_upstream(ap):
    ap.FEATURES = list(ap.FEATURES) + [
        ("upstream", 1.5, ("llama.cpp", "tools/server", "llama-server", "modelcontextprotocol"),
         "имена апстримных деревьев", "якорь")]


def drop_readme(ap):
    ap.FEATURES = [(sec, w, tuple(x for x in ph if x != "readme"), why, kind)
                   for sec, w, ph, why, kind in ap.FEATURES]


def v9(ap):
    drop_readme(ap)
    ap.FEATURES = list(ap.FEATURES) + [
        ("upstream", 1.5, ("tools/server", "llama-server"), "имена апстримных tools", "якорь")]


def v10(ap):
    drop_readme(ap)
    ap.FEATURES = list(ap.FEATURES) + [
        ("upstream", 1.5, ("tools/server", "llama-server", "modelcontextprotocol"),
         "имена апстримных tools", "якорь")]


def main() -> int:
    run("контроль (волна 2)")
    run("V1 без консольной темы", san_topic)
    run("V2 якоря scripts", add_scripts)
    run("V3 якоря upstream", add_upstream)
    run("V4 соседская коррекция", post=neighbour_fix)
    run("V5 голос начала", head_vote)
    run("V6 комбинация 2+3+5", lambda ap: (add_scripts(ap), add_upstream(ap), head_vote(ap)))
    run("V7 без якоря readme", drop_readme)
    run("V8 без readme + upstream", lambda ap: (drop_readme(ap), add_upstream(ap)))
    run("V9 без readme + tools/server", v9)
    run("V10 V9 + mcp", v10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
