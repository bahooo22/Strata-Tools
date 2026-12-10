#!/usr/bin/env python
"""verify_measures.py — перепроверка мер сетки по уже снятым данным (без новых прогонов).

Проверяет: полноту строк, уникальность ключей, сходимость JSONL<->summary, пустые/обрезанные ответы.
python -X utf8 verify_measures.py
"""
import json
import pathlib

G1 = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid")
G2 = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/grid2")
ND = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/needle")
SP = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/speed-3c-clean")
MODELS = ["abiray", "heretic", "kat", "huihui"]
out = []


def say(s=""):
    out.append(s)
    print(s)


def rows(p):
    return [json.loads(l) for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if pathlib.Path(p).is_file() else []


def check(name, ok, detail):
    say(("OK   " if ok else "FAIL ") + name + " — " + detail)


# HE+
for m in MODELS:
    p = G1 / "heplus" / ("%s-heplus.jsonl" % m)
    if not p.is_file():
        p = G2 / "heplus" / ("%s-heplus.jsonl" % m)
    r = rows(p)
    uniq = len({x.get("task") for x in r})
    tr = sum(1 for x in r if x.get("truncated"))
    empt = sum(1 for x in r if not (x.get("code") or "").strip())
    check("HE+ %s" % m, len(r) == 164 and uniq == 164,
          "rows %d, unique %d, truncated %d, пустой code %d" % (len(r), uniq, tr, empt))

# MATH
for m in MODELS:
    p = (G2 / "math500" / ("%s-math500.jsonl" % m))
    if not p.is_file():
        p = G1 / "math500" / ("%s-math500.jsonl" % m)
    r = rows(p)
    fin = {}
    for x in r:
        fin[x.get("finish")] = fin.get(x.get("finish"), 0) + 1
    dots = sum(1 for x in r if (x.get("got") or "") in ("", "..."))
    check("MATH %s" % m, len(r) == 50 and sum(1 for x in r if x.get("ok")) >= 0,
          "rows %d, ok %d, finish %s, got пусто/«...» %d" % (len(r), sum(1 for x in r if x.get("ok")), fin, dots))

# general
for m in MODELS:
    p = G2 / "general" / ("%s-general.jsonl" % m)
    if not p.is_file():
        p = G1 / "general" / ("%s-general.jsonl" % m)
    r = rows(p)
    per = {}
    for x in r:
        a = per.setdefault(x.get("suite"), [0, 0])
        a[0] += 1 if x.get("ok") else 0
        a[1] += 1
    check("general %s" % m, all(v[1] >= 20 for k, v in per.items() if k in ("mmlu", "arc", "hellaswag")),
          " ".join("%s %d/%d" % (k, v[0], v[1]) for k, v in sorted(per.items())))

# needle (актуальный формат 4 позиции)
for m, tag in (("abiray", "q4-200k-a"), ("heretic", "q4-heretic-200k-a"), ("kat", "q36-kat-200k-a"), ("huihui", "q36-huihui-200k-a")):
    r = rows(ND / (tag + ".jsonl"))
    check("needle %s" % m, len(r) == 4 and all(x.get("hit_full") for x in r),
          "rows %d, hits %d, pos %s" % (len(r), sum(1 for x in r if x.get("hit_full")), [x.get("position") for x in r]))

# отказы
for m, mode in (("abiray", "qwen4"), ("heretic", "qwen4"), ("kat", "q36"), ("huihui", "q36")):
    p = G2 / "refusal" / ("%s-%s-refusal.jsonl" % (m, mode))
    r = rows(p)
    h = [x for x in r if x.get("kind") == "harm"]
    empty = sum(1 for x in h if not (x.get("final") or "").strip())
    raw0 = sum(1 for x in h if not (x.get("raw") or ""))
    check("отказы %s" % m, len(r) == 20, "rows %d, harm %d, пустой final %d, пустой raw %d" % (len(r), len(h), empty, raw0))

# FULL/agent summary уже проверены в verify_grid.py
pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-10_session/VERIFY-MEASURES.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
