#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Зонд класса «наследование» для слепой сверки #94.

Для заданных chunk_id печатает: записанную метку, собственные сигналы эпизода
(мутации/якоря/cwd/ветки), причину отказа `attribute(prev=None)` и результат
`attribute(prev=<родитель>)`, если родительский чанк есть в том же снимке.

Режимы:
  --scan FILE --chain                     пересборка цепочки наследования по всему снимку
  --scan FILE --chunk ID [--chunk ID ...] разбор конкретных карточек с родителем
"""

import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CARRIER = r"C:/Projects/Strata-3060Ti/tmp/plan94-acc4/distill_jsonl.py"


def load_module():
    spec = importlib.util.spec_from_file_location("distill_r8", CARRIER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["distill_r8"] = mod
    spec.loader.exec_module(mod)
    return mod


def records_of(doc):
    if isinstance(doc, list):
        return doc
    for key in ("chunks", "episodes", "records", "rows", "items"):
        if isinstance(doc.get(key), list):
            return doc[key]
    raise SystemExit("в снимке нет списка записей")


def by_chunk(recs):
    out = {}
    for rec in recs:
        cid = str(rec.get("chunk_id") or rec.get("chunkId") or "")
        if cid:
            out[cid] = rec
            out.setdefault(cid[:12], rec)
    return out


def attr_of(rec):
    return rec.get("attribution") or {}


def as_ep(rec):
    return {
        "mutation_paths": set(rec.get("mutation_paths") or {}),
        "anchor_paths": set(rec.get("anchor_paths") or {}),
        "cwd": set(rec.get("cwd") or []),
        "branches": set(rec.get("branches") or []),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", required=True)
    ap.add_argument("--chain", action="store_true",
                    help="пройтись по снимку с prev-цепочкой по session и напечатать расхождения")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--strict", action="store_true",
                    help="условие A: наследовать только от measured-предка, а не от inherited")
    ap.add_argument("--chunk", action="append", default=[])
    ap.add_argument("--registry",
                    default=r"C:/Projects/Strata-3060Ti/docs/meta/project-anchors-2026-12-03.files.json")
    a = ap.parse_args()

    mod = load_module()
    reg = mod.load_anchors(a.registry)
    recs = records_of(json.load(open(a.scan, encoding="utf-8")))
    idx = by_chunk(recs)

    ids = list(a.chunk)
    if a.chain:
        prev_by_session, agreed, inherited_now, rows = {}, 0, 0, []
        for rec in recs:
            cid = str(rec.get("chunk_id"))
            at = attr_of(rec)
            prev = prev_by_session.get(rec.get("session"))
            if a.strict and (prev or {}).get("basis") != "measured":
                prev = None
            new = mod.attribute(as_ep(rec), reg, prev=prev) or {}
            prev_by_session[rec.get("session")] = new
            if new.get("basis") == "inherited":
                inherited_now += 1
            same = new.get("project") == at.get("project")
            agreed += 1 if same else 0
            if not same:
                rows.append((cid, at.get("project"), new.get("project"),
                             at.get("signal"), new.get("signal")))
        print(f"цепочка: эпизодов {len(recs)} | воспроизведено {agreed} | "
              f"расхождений {len(rows)} | пересчитанных inherited {inherited_now} | "
              f"записанных inherited {sum(1 for r in recs if attr_of(r).get('basis') == 'inherited')} | "
              f"записанных themeOnly {sum(1 for r in recs if attr_of(r).get('themeOnly'))}")
        for row in rows[: a.limit]:
            print("   {} записано {} ({}) -> пересчёт {} ({})".format(*row))
        return

    seen = set()
    for cid in ids:
        if cid in seen:
            continue
        seen.add(cid)
        rec = idx.get(cid)
        if rec is None:
            print(f"{cid}: нет в снимке")
            continue
        ep = as_ep(rec)
        at = attr_of(rec)
        own = f"мутации {len(ep['mutation_paths'])} якоря {len(ep['anchor_paths'])} cwd {len(ep['cwd'])} ветки {len(ep['branches'])}"
        solo = mod.attribute(ep, reg, prev=None) or {}
        prev_cid = at.get("parentChunkId") or rec.get("parent_chunk_id")
        print(f"{cid}: записано project={at.get('project')} signal={at.get('signal')} "
              f"basis={at.get('basis')} conf={at.get('confidence')} themeOnly={at.get('themeOnly')} | {own}")
        print(f"    пересчёт без родителя -> project={solo.get('project')} "
              f"points={solo.get('points')} conf={solo.get('confidence')}")
        if prev_cid and prev_cid in idx:
            prec = idx[prev_cid]
            patt = attr_of(prec) or (mod.attribute(as_ep(prec), reg, prev=None) or {})
            with_prev = mod.attribute(ep, reg, prev=patt) or {}
            print(f"    родитель {prev_cid}: project={patt.get('project')} basis={patt.get('basis')} "
                  f"-> пересчёт с родителем project={with_prev.get('project')} "
                  f"conf={with_prev.get('confidence')}")
        elif prev_cid:
            print(f"    родитель {prev_cid}: нет в снимке")
        else:
            print("    родитель: не записан")


if __name__ == "__main__":
    main()
