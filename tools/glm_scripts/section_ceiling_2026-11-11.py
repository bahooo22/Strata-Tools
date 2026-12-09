#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Потолок раскладки по разделам: чем ограничены 80 % и что вообще даёт порог 90 %.

Мера §2.5 требует «секция >= 90 %» (36 совпадений из 40), конвейер даёт 80.0 % (32). Как и в
замере по тегам, прежде чем трогать пороги, надо измерить верхнюю грань механизма, а не
подгонять правило под корпус. Промахи различаются по трём механизмам:

  слепая зона     — у размеченного раздела в тексте нет ни одного якоря ни в теме, ни в теле,
                    ни в итоге: никакое лексическое правило его не вытащит, только rules.json;
  недобор         — якоря есть, но плотности или отрыва не хватает, и конвейер воздержался
                    (сегмент уехал в «ждут проверки»); порог воздержания можно снижать, но это
                    торг с переобучением, а не находка признака;
  перехват        — лидером стал чужой рабочий раздел с большей плотностью: чтобы выиграть спор,
                    надо доказать, что разметчик выбирал по признаку, которого в скоринге нет.

Замер печатает по каждому промаху числа трёх окон (тема, тело, итог) так, как их считает сам
classify, и вердикт механизма. Ожидаемый результат: если «слепых» и «перехваченных» больше, чем
остаток до порога, 90 % легитимно недостижимо и честный ответ — механизм переопределения.
"""
import json
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                     # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
              "2026-11-11_session/label-corpus.json")


def window_scores(entry, allowed):
    """Голоса разделов по трём окнам доказательства — те же вызовы, что делает classify."""
    out = {}
    for name, text, feats, idf in (
            ("topic", ap.raw(entry, "topic"), ap.TOPIC_FEATURES, ap._IDF_TOPIC),
            ("body", ap.wide_text(entry), ap.FEATURES, ap._IDF_BODY),
            ("outcome", ap.raw(entry, "outcome"), ap.FEATURES, ap._IDF_BODY)):
        sc, _tr, _hits, anc, den = ap.scores_of(text, allowed, feats, idf)
        out[name] = {"score": sc, "anchors": anc, "density": den}
    return out


def mechanism(want, got, w):
    """Один из трёх механизмов промаха по числам окон, а не по нашему желанию."""
    anchors = any(want in w[name]["anchors"] for name in ("topic", "body", "outcome"))
    if not anchors:
        return "слепая зона"
    if not got:
        return "недобор"
    body = w["body"]
    dens = sorted(((s, body["density"].get(s, 0.0)) for s in body["anchors"]),
                  key=lambda kv: -kv[1])
    if dens and dens[0][0] == want:
        return "недобор (наш раздел был лидером)"
    return "перехват"


def best(d, floor=0.0):
    """Лидер словаря по убыванию, или пустая строка, если он не набирает даже нижнего пола."""
    rank = sorted(d.items(), key=lambda kv: -kv[1])
    return rank[0][0] if rank and rank[0][1] >= floor else ""


def policies(got, w, nudge):
    """Предсказания шести правил одного семейства — чтобы видеть потолок, а не одну точку.

    Все шесть берут голоса и плотности из тех же FEATURES и TOPIC_FEATURES, что и конвейер:
    потолок меряется относительно текущего словаря, а не бесконечного. Добавлять в словарь
    фразу под каждый промах — подгонка под разметку, а не мера.
    """
    b, t, o = w["body"], w["topic"], w["outcome"]
    return {
        "конвейер (как сейчас)": got,
        "плотность тела, без отрыва и без блокировки по реплике": best(b["density"], ap.BODY_DENSITY_MIN),
        "плотность тела + блокировка по реплике управления":
            "" if nudge else best(b["density"], ap.BODY_DENSITY_MIN),
        "плоский голос тела": best(b["score"], ap.TOPIC_MIN),
        "тема, иначе плотность тела": best(t["score"], ap.TOPIC_MIN)
                                      or best(b["density"], ap.BODY_DENSITY_MIN),
        "сумма голосов трёх окон": best({s: t["score"].get(s, 0.0) + b["score"].get(s, 0.0)
                                            + o["score"].get(s, 0.0)
                                         for s in set(t["score"]) | set(b["score"])
                                         | set(o["score"])}, ap.TOPIC_MIN),
    }


def main(argv):
    want_ids = set(a for a in argv if not a.startswith("--"))
    if not CORPUS.exists():
        print("корпус не читается: %s — проверка не состоялась" % CORPUS)
        return 2
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    if not corpus:
        print("корпус пуст — проверка не состоялась")
        return 2
    root = ap.Root()
    entries = list(ap.iter_inbox(root))
    ap.fit_idf(entries)
    allowed = ap.allowed_sections(root)
    by_id = {e["id"]: e for e in entries}
    miss = []
    hit = 0
    tally = {}
    for c in corpus:
        e = by_id.get(c["id"])
        if e is None:
            print("нет сегмента %s в inbox" % c["id"][:6])
            continue
        ap.classify(e, [], allowed, ap.topics_of(), ap.MIN_CONFIDENCE)
        want, got = c["section"], e["section"]
        w = window_scores(e, allowed)
        pred = policies(got, w, bool(ap.RE_NUDGE.search(ap.raw(e, "topic"))))
        for name, value in pred.items():
            tally[name] = tally.get(name, 0) + (1 if (value or "imported") == want else 0)
        if want == got:
            hit += 1
            continue
        miss.append((c, e, want, got, w, pred))
    n = len(corpus)
    print("=" * 100)
    print("совпадений с разметкой: %d/%d = %.1f %% | порог 90 %% требует %d"
          % (hit, n, 100.0 * hit / n, -(-9 * n // 10)))
    print("потолок семейства правил на том же словаре признаков (пустое = imported):")
    for name, value in sorted(tally.items(), key=lambda kv: -kv[1]):
        print("  %-58s %2d/%d = %5.1f %%" % (name, value, n, 100.0 * value / n))
    by_mech = {}
    for c, e, want, got, w, pred in miss:
        by_mech.setdefault(mechanism(want, got, w), []).append(c["id"][:6])
    for mech, ids in sorted(by_mech.items(), key=lambda kv: -len(kv[1])):
        print("  %-34s %2d  %s" % (mech, len(ids), " ".join(ids)))
    print("-" * 100)
    shown = [m for m in miss if not want_ids or m[0]["id"][:6] in want_ids]
    for c, e, want, got, w, pred in shown:
        saved = [name for name, value in pred.items() if (value or "imported") == want]
        print("%s  метка %-13s конвейер %-13s conf %.2f  байт %d  | %s"
              % (c["id"][:6], want, got or "(ждут проверки)", e.get("confidence", 0.0),
                 e.get("bytes", 0), mechanism(want, got, w)))
        print("  тема:   %r" % ap.raw(e, "topic")[:150])
        print("  почему так разметили: %s" % (c.get("why") or "").strip()[:200])
        print("  спасло бы правило: %s" % (", ".join(saved) if saved else "ни одно из шести"))
        for name, label in (("topic", "окно темы  "), ("body", "окно тела  "),
                            ("outcome", "окно итога ")):
            wv = w[name]
            rank = sorted(((s, v) for s, v in wv["score"].items()), key=lambda kv: -kv[1])[:4]
            dens = sorted(((s, v) for s, v in wv["density"].items()), key=lambda kv: -kv[1])[:4]
            print("  %s голоса %s | плотности %s | наш раздел: якорей %d, голос %0.2f, плотность %0.2f"
                  % (label,
                     ", ".join("%s %0.2f" % (s, v) for s, v in rank) or "нет",
                     ", ".join("%s %0.2f" % (s, v) for s, v in dens) or "нет",
                     len(wv["anchors"].get(want, [])), wv["score"].get(want, 0.0),
                     wv["density"].get(want, 0.0)))
        print("  trace: %s" % " | ".join(e.get("trace", [])[-2:]))
    print("показано промахов: %d из %d" % (len(shown), len(miss)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
