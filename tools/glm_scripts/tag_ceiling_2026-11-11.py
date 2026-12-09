#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Потолок тегирующих политик: что вообще способна дать лексика словаря STRATA_TOPICS.

Мера §2.5 требует «теги f1 >= 80 %», конвейер даёт 56.7 %. Прежде чем трогать пороги,
надо измерить верхнюю грань: для каждого размеченного тега — встречается ли хоть одна его
контрольная фраза в окне доказательства. Потолок ниже порога означает, что 80 % недостижимы
никаким частотным правилом при этом окне и словаре, и честный ответ — расширять окно или
пользоваться rules.json, а не подкручивать пороги под корпус.

Окна сравниваются четыре: первая строка темы (как решал раздел), реплика человека целиком,
та же реплика плюс итог сегмента, и всё это вместе с телом. Для тела сетка по ПЛОТНОСТИ
вхождений на 10 КБ — тот же принцип, что уже принят для раздела (BODY_DENSITY_MIN), а не
новое правило: частота в простыне на 300 КБ равна упоминанию, а не теме.
"""
import json
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import build_manifest as bm                      # noqa: E402
import inbox_autopilot as ap                     # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
              "2026-11-11_session/label-corpus.json")


def f1_sets(want, got):
    if not want and not got:
        return 1.0
    if not want or not got:
        return 0.0
    return 2.0 * len(want & got) / (len(want) + len(got))


def phrase_any(low, checks):
    return any(bm.phrase_hit(low, c) for c in checks)


def occ_in(low, checks):
    fb = [c for c in checks if bm.phrase_hit(low, c)]
    return len(fb), sum(ap.phrase_count(low, c) for c in fb)


def win_topic(e):
    return (ap.raw(e, "topic") + "\n" + ap.raw(e, "outcome")).lower()


def win_human(e):
    return (ap.raw(e, "human") + "\n" + ap.raw(e, "outcome")).lower()


def ceiling(rows, win_fn, use_body):
    """Верхняя грань: предсказываем ровно те РАЗМЕЧЕННЫЕ теги, чья лексика видна в окне."""
    tot = 0.0
    blind = []
    for c, e, want in rows:
        low = win_fn(e)
        body_low = ap.wide_text(e).lower()
        present = set()
        for t in topics_global:
            checks = [x for x in (t.get("check") or []) if x]
            if not checks or not t.get("key") or t["key"] not in want:
                continue
            if phrase_any(low, checks) or (use_body and phrase_any(body_low, checks)):
                present.add(t["key"])
        tot += f1_sets(want, present)
        if want - present:
            blind.append("%s: размечено %s, лексически видно %s"
                         % (c["id"][:6], ",".join(sorted(want)) or "—",
                            ",".join(sorted(present)) or "—"))
    return 100.0 * tot / len(rows), blind


def policy_window(topics, low, cap):
    """Тег доказан окном: хотя бы одна контрольная фраза реплики человека или итога."""
    got = []
    for t in topics:
        checks = [x for x in (t.get("check") or []) if x]
        if not checks or not t.get("key"):
            continue
        nd, oc = occ_in(low, checks)
        if nd:
            got.append((nd * ap.TAG_REQ_GAIN + oc, oc, t["key"]))
    got.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return {k for _g, _o, k in got[:cap]}


def policy_window_body(topics, low, body_low, dens, cap):
    """Окно решает само; тело добавляет тег только если его лексика плотная.

    `dens` — вхождений контрольных фраз темы на 10 КБ тела. При dens = 0 правило
    вырождается в «фраза где угодно в теле», что уже измерено и дало precision 25 %.
    """
    got = []
    kb = max(len(body_low) / 1024.0, 1.0)
    for t in topics:
        checks = [x for x in (t.get("check") or []) if x]
        if not checks or not t.get("key"):
            continue
        nd_w, oc_w = occ_in(low, checks)
        nd_b, oc_b = occ_in(body_low, checks)
        d = oc_b / kb
        proved = nd_w > 0 or (nd_b >= ap.TAG_MIN_DISTINCT and d >= dens)
        if not proved:
            continue
        got.append((nd_w * ap.TAG_REQ_GAIN + (d if nd_b >= ap.TAG_MIN_DISTINCT else 0.0),
                    oc_w + oc_b, t["key"]))
    got.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return {k for _g, _o, k in got[:cap]}


def score(rows, fn):
    tot = tp = fp = fns = 0
    for c, e, want in rows:
        got = fn(e)
        tot += f1_sets(want, got)
        tp += len(want & got)
        fp += len(got - want)
        fns += len(want - got)
    prec = 100.0 * tp / (tp + fp) if tp + fp else 0.0
    rec = 100.0 * tp / (tp + fns) if tp + fns else 0.0
    return 100.0 * tot / len(rows), prec, rec, tp, fp, fns


topics_global = []


def main(argv):
    cap = int(argv[0]) if argv and argv[0].isdigit() else ap.TAG_MAX
    root = ap.Root()
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    if not corpus:
        print("корпус пуст — проверка не состоялась")
        return 2
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    topics_global.extend(ap.topics_of())
    by_id = {e["id"]: e for e in entries}
    rows = []
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            print("нет сегмента %s в inbox — мера неполная" % c.get("id"))
            continue
        ap.classify(e, [], ap.allowed_sections(root), topics_global, ap.MIN_CONFIDENCE)
        rows.append((c, e, set(c.get("tags") or [])))
    print("=" * 100)
    print("сегментов: %d, с размеченными тегами: %d, всего размечено тегов: %d, лимит тегов: %d"
          % (len(rows), sum(1 for r in rows if r[2]), sum(len(r[2]) for r in rows), cap))
    print("длина окна: первая строка темы %d знаков против всей реплики человека %d "
          "(медианы по корпусу)"
          % (median([len(ap.raw(e, "topic")) for _c, e, _w in rows]),
             median([len(ap.raw(e, "human")) for _c, e, _w in rows])))

    print("-" * 100)
    for name, win, ub in (("потолок: первая строка темы + итог", win_topic, False),
                          ("потолок: вся реплика человека + итог", win_human, False),
                          ("потолок: реплика+итог ИЛИ тело", win_human, True)):
        pct, blind = ceiling(rows, win, ub)
        print("%-40s macro F1 = %0.1f %%" % (name, pct))
        for m in blind:
            print("    невидим: %s" % m)

    print("-" * 100)
    variants = [("конвейер сейчас", lambda e: set(e["tags"])),
                ("окно: тема+итог", lambda e: policy_window(topics_global, win_topic(e), cap)),
                ("окно: реплика+итог", lambda e: policy_window(topics_global, win_human(e), cap))]
    for d in (0.5, 1.0, 2.0, 3.0, 5.0):
        variants.append(("реплика+итог, тело при плотности >=%0.1f/10 КБ" % d,
                         lambda e, d=d: policy_window_body(topics_global, win_human(e),
                                                           ap.wide_text(e).lower(), d, cap)))
    for name, fn in variants:
        pct, prec, rec, tp, fp, fns = score(rows, fn)
        print("%-46s macro F1 %0.1f %%  precision %0.1f %%  recall %0.1f %%  "
              "tp %2d fp %3d fn %2d" % (name, pct, prec, rec, tp, fp, fns))
    return 0


def median(xs):
    s = sorted(xs)
    return s[len(s) // 2] if s else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
