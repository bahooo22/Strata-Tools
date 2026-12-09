# -*- coding: utf-8 -*-
"""Цена границы алиасов на текущем каноне docs: три варианта без правки дерева.

Нужно согласовать с ревью N: её оценка «цена 75 из 2829» против цифр пакета A «−63 / −64
назначений». Разница в том, что число подстрочных срабатываний (312 пар / 257 документов в
glm/…/measure.json) не равно чистой цене: тема часто подтверждается другим алиасом или полем,
поэтому снимается не каждое срабатывание. Мера считает именно чистую цену на живом движке
канона, тремя вариантами границы для не-ASCII фраз.

Дерево не меняется: `tag_migrate.py` импортируется из канона, варианты подставляются
монкипатчем `phrase_hit` в памяти процесса. `Z:`/`P:`/`L:` не открываются.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
sys.path.insert(0, str(DOCS))
import tag_migrate as tm  # noqa: E402

ORIG = tm.phrase_hit
VARIANTS = ("canon", "none", "both")


def make_patch(mode):
    def patched(low, phrase):
        p = phrase.lower()
        if tm.WORDY.match(p):
            return re.search(r"(?<![0-9a-z])" + re.escape(p) + r"(?![0-9a-z])", low) is not None
        if not (p and p[0].isalnum() and p[-1].isalnum()):
            return p in low
        if mode == "canon":
            return tm._left_edge_rx(p).search(low) is not None
        if mode == "none":
            return p in low
        return re.search(r"(?<![^\W_])" + re.escape(p) + r"(?![^\W_])", low) is not None
    return patched


def run_variant(mode, corpus, cat, limit=None):
    tm.phrase_hit = make_patch(mode)
    tm._LEFT_EDGE.clear()
    rows = {}
    for rec in corpus:
        auto, _review, _scores = tm.classify_scored(rec, cat, use_body=True, limit=limit)
        rows[rec["path"]] = sorted(auto)
    tm.phrase_hit = ORIG
    return rows


def summarize(rows, base=None):
    pairs = {(path, tag) for path, tags in rows.items() for tag in tags}
    out = {"assignments": len(pairs), "docs": sum(1 for v in rows.values() if v),
           "logs_docs": sum(1 for v in rows.values() if "topic:logs" in v),
           "distinct_topics": len({tag for v in rows.values() for tag in v})}
    if base is not None:
        bpairs = {(path, tag) for path, tags in base.items() for tag in tags}
        only_base = bpairs - pairs
        only_new = pairs - bpairs
        out.update({"vs_base_removed": len(only_base), "vs_base_added": len(only_new),
                    "changed_sets": sum(1 for k in set(rows) | set(base)
                                        if sorted(rows.get(k, [])) != sorted(base.get(k, []))),
                    "removed_by_topic": _topic_tally(only_base),
                    "removed_docs_only_logs": sum(
                        1 for k in {p for p, _ in only_base}
                        if "topic:logs" in base.get(k, [])
                        and "topic:logs" not in rows.get(k, []))})
    return out


def _topic_tally(pairs):
    tally = {}
    for _path, tag in pairs:
        tally[tag] = tally.get(tag, 0) + 1
    return dict(sorted(tally.items(), key=lambda kv: -kv[1])[:8])


def measure(limit_note, limit):
    cat = tm.load_catalog(tm.DEFAULT_CATALOG)
    corpus = tm.load_data_corpus(tm.DATA)
    rep = {"corpus": len(corpus), "catalog_keys": len(cat), "body": limit_note, "variants": {}}
    base = run_variant("canon", corpus, cat, limit)
    rep["variants"]["canon"] = summarize(base)
    for mode in ("none", "both"):
        rep["variants"][mode] = summarize(run_variant(mode, corpus, cat, limit), base)
    return rep


def selftest() -> int:
    low = "каталог и диалог, сборка ядра, памяти нет"
    checks = [
        (not ORIG(low, "лог"), "канон не должен матчить «лог» в «каталог»"),
        (ORIG(low, "сборк"), "стеменный алиас обязан матчиться без правой границы"),
        (make_patch("none")(low, "лог"), "вариант none обязан матчить подстроку"),
        (not make_patch("both")(low, "сборк"), "вариант both обязан резать стемы"),
    ]
    bad = [name for ok, name in checks if not ok]
    if bad:
        print("SELFTEST FAIL: " + "; ".join(bad))
        return 1
    print("SELFTEST OK (4 ожидания: граница канона, стемы, none, both)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out-dir", type=pathlib.Path,
                    default=GLM / "2026-12-02_session/docs-tags-taxonomy")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    rep = {"schemaVersion": 1, "full_body": measure("полное тело (limit=None)", None)}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / "boundary-price-canon-2026-12-02.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    canon = rep["full_body"]["variants"]["canon"]
    print(json.dumps(rep["full_body"], ensure_ascii=False, indent=1))
    ref = GLM / "2026-12-02_session"
    prev = None
    for cand in (ref / "docs-tags-taxonomy/measure.json", pathlib.Path("E:/tmp/tags_measure/measure.json")):
        if cand.exists():
            prev = json.loads(cand.read_text(encoding="utf-8"))
            break
    if prev is not None and canon["assignments"] != prev["auto_rows_full"]:
        print(f"rc=4: контроль не сошёлся — авто-строк {canon['assignments']} против "
              f"{prev['auto_rows_full']} в measure.json (движок или корпус изменились)")
        return 4
    if prev is None:
        print("rc=4: нет предыдущей меры для контроля — вывод не принимается")
        return 4
    print("контроль: авто-строк канона совпал с measure.json:", prev["auto_rows_full"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
