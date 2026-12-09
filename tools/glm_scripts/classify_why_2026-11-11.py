#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Почему классификатор промахнулся: разбор окон по указанным сегментам.

`--labelcheck` печатает два первых признака промаха и обрезает их до 120 знаков. Этого мало,
чтобы отличить «классификатор слеп» от «разметка спорная»: не видно, есть ли у ожидаемого
раздела якорь хоть в одном окне и чем именно решён раздел. Скрипт ничего не пишет и вердикт
меры не меняет — только пересчитывает те же окна и печатает их целиком.

    python classify_why_2026-11-11.py            # все промахи по разделу
    python classify_why_2026-11-11.py 0791c4 ... # только эти id (префикс 6 знаков)
"""

import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))

import inbox_autopilot as ap   # noqa: E402
import split_chat_export as sce  # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/label-corpus.json")


def window(name, text, allowed, features, idf):
    """Одно окно: счёт, якоря и плотность по всем разделам, которых коснулся текст."""
    sc, _tr, hits, anc, den = ap.scores_of(text, allowed, features, idf)
    rows = sorted(sc.items(), key=lambda kv: -kv[1])
    print("  %s:" % name)
    for section, value in rows:
        marks = ",".join(sorted(set(anc.get(section, [])))) or "-"
        print("    %-13s +%5.2f  плотн %5.2f  якорей %d  [%s]  всего фраз %d"
              % (section, value, den.get(section, 0.0), len(set(anc.get(section, []))),
                 marks[:80], hits.get(section, 0)))
    if not rows:
        print("    (ни одного признака)")
    return sc, anc, den


def oracle(root, corpus, entries):
    """Потолок «возьми лидера» — мера того, чего достигает любой выбор одного лидера.

    Нужна, чтобы отличить «классификатор плохо настроен» от «в тексте нет доказательств»:
    считаются три лидера по всему корпусу (по сумме счёта тела, по плотности якорей
    тела, по сумме трёх окон). Если ни один лидер не доходит до порога, доводить весовую схему
    дальше нечем: остаётся только переобучение на разметке, а оно и есть подгонка.
    """
    secs = ap.allowed_sections(root)
    by_id = {e["id"]: e for e in entries}
    leaders = {"счёт тела": [0, 0], "плотность тела": [0, 0], "счёт трёх окон": [0, 0]}
    work_leaders = {k: [0, 0] for k in leaders}
    n_work = n_now = hit_work = hit_imp = 0
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        want = c.get("section")
        # Раздел «ждут проверки» лидер-правилом не получается: его никто не набирает, потому что
        # это не признак, а отсутствие доказательства. Поэтому потолок считается и по всему
        # корпусу, и отдельно по сегментам с рабочим разделом.
        work = want != ap.IMPORTED_NAME
        n_work += 1 if work else 0
        n_now += 1 if e["section"] == want else 0
        hit_work += 1 if work and e["section"] == want else 0
        hit_imp += 1 if not work and e["section"] == want else 0
        sc_t, _x, _y, _z, _d = ap.scores_of(ap.raw(e, "topic"), secs, ap.TOPIC_FEATURES, ap._IDF_TOPIC)
        sc_b, _x, _y, anc_b, den_b = ap.scores_of(ap.wide_text(e), secs, ap.FEATURES, ap._IDF_BODY)
        sc_o, _x, _y, _z, _d = ap.scores_of(ap.raw(e, "outcome"), secs, ap.FEATURES, ap._IDF_BODY)
        tot = {s: sc_t.get(s, 0.0) + sc_b.get(s, 0.0) + sc_o.get(s, 0.0)
               for s in set(sc_t) | set(sc_b) | set(sc_o)}
        dens = {s: v for s, v in den_b.items() if len(set(anc_b.get(s, []))) >= ap.BODY_ANCHOR_MIN}
        for name, table in (("счёт тела", sc_b), ("плотность тела", dens), ("счёт трёх окон", tot)):
            hit = table.get(want, 0.0)
            best = max(table.items(), key=lambda kv: kv[1])[0] if table else None
            leaders[name][0] += 1 if best == want else 0
            leaders[name][1] += 1 if hit > 0 else 0
            if work:
                work_leaders[name][0] += 1 if best == want else 0
                work_leaders[name][1] += 1 if hit > 0 else 0
    print("=" * 100)
    print("потолок выбора лидера: корпус n=%d, из них с рабочим разделом n=%d, "
          "остальные %d помечены «ждут проверки»" % (len(corpus), n_work, len(corpus) - n_work))
    print("конвейер целиком: %d/%d = %5.1f %%;  по сегментам с рабочим разделом %d/%d = %5.1f %%;  "
          "по «ждут проверки» %d/%d = %5.1f %%"
          % (n_now, len(corpus), 100.0 * n_now / len(corpus),
             hit_work, n_work, 100.0 * hit_work / n_work if n_work else 0.0,
             hit_imp, len(corpus) - n_work,
             100.0 * hit_imp / (len(corpus) - n_work) if len(corpus) != n_work else 0.0))
    for name, (exact, present) in sorted(leaders.items(), key=lambda kv: -kv[1][0]):
        w_exact, w_present = work_leaders[name]
        print("  %-17s всё: %2d/%d = %5.1f %%   рабочие: %2d/%d = %5.1f %%   |  ожидаемый "
              "раздел имел признак (только рабочие): %2d/%d = %5.1f %%"
              % (name, exact, len(corpus), 100.0 * exact / len(corpus),
                 w_exact, n_work, 100.0 * w_exact / n_work if n_work else 0.0,
                 w_present, n_work, 100.0 * w_present / n_work if n_work else 0.0))
    return leaders


def main(argv):
    want = set(a for a in argv if not a.startswith("--"))
    if "--oracle" in argv:
        root = ap.Root()
        corpus = ap.load_json(CORPUS, None)
        if not corpus:
            print("корпус не читается: %s" % CORPUS)
            return 2
        entries = list(ap.iter_inbox(root))
        ap.fit_idf(entries)
        for e in entries:
            ap.classify(e, ap.load_rules(root), ap.allowed_sections(root),
                        ap.topics_of(), ap.MIN_CONFIDENCE)
        oracle(root, corpus, entries)
        return 0
    root = ap.Root()
    rules, secs, tpcs = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    by_id = {}
    for e in entries:
        ap.classify(e, rules, secs, tpcs, ap.MIN_CONFIDENCE)
        by_id[e["id"]] = e
    corpus = ap.load_json(CORPUS, None)
    if not corpus:
        print("корпус не читается: %s" % CORPUS)
        return 2
    shown = 0
    for c in corpus:
        e = by_id.get(c.get("id"))
        if e is None:
            continue
        bad = e["section"] != c.get("section")
        if (want and not any(e["id"].startswith(w) for w in want)) or (not want and not bad):
            continue
        shown += 1
        print("=" * 100)
        print("%s  ждём %-13s получили %-13s  уверенность %0.2f  байт %d  язык %s"
              % (e["id"][:6], c.get("section"), e["section"], e["confidence"],
                 e.get("bytes", 0), e.get("lang")))
        print("  теги: ждём %s | получили %s"
              % (",".join(sorted(c.get("tags") or [])) or "-", ",".join(e["tags"]) or "-"))
        topic, outcome = ap.raw(e, "topic"), ap.raw(e, "outcome")
        body = ap.wide_text(e)
        print("  тема: %s" % sce.public_text(topic)[:200].replace("\n", " "))
        print("  итог: %s" % sce.public_text(outcome)[:200].replace("\n", " "))
        print("  тело: %d знаков" % len(body))
        window("тема", topic, secs, ap.TOPIC_FEATURES, ap._IDF_TOPIC)
        window("тело", body, secs, ap.FEATURES, ap._IDF_BODY)
        window("итог", outcome, secs, ap.FEATURES, ap._IDF_BODY)
        print("  trace:")
        for line in e.get("trace") or []:
            print("    - %s" % line)
    print("=" * 100)
    print("показано сегментов: %d" % shown)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
