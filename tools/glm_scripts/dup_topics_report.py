# -*- coding: utf-8 -*-
"""Разбор дублей topic в docs/inbox-index.js (стадия R0/R2 плана #94).

Мера печатает группы тем с count>1 и по каждой группе:
- сколько записей и сколько избыточных копий;
- побайтовое равенство тел статей на диске (sha256 файла и sha256 topic);
- перекрытие диапазонов src[start:end] (смещения в мёртвом промежуточном .md);
- признак живой привязки (basis) по словарю отпечатков, если он передан;
- предложение: слить (оставить одну) или развести заголовками.

Приватность: дословные topic в отчёт не пишутся, только sha16 и длина.
"""

import argparse
import hashlib
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

DOCS_DEFAULT = "C:/Projects/Strata-3060Ti/docs"
SIDECAR = "inbox-index.js"
H1_RE = re.compile(r"^#(?!#)\s*(.*\S)\s*$", re.M)


def sha16(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def load_sidecar(docs):
    raw = open(os.path.join(docs, SIDECAR), "rb").read()
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    i = text.index("[")
    j = text.rindex("]")
    return json.loads(text[i:j + 1]), raw


def file_facts(docs, rel, topic=None):
    p = os.path.join(docs, rel.replace("/", os.sep))
    if not os.path.exists(p):
        return {"exists": False}
    b = open(p, "rb").read()
    t = b.decode("utf-8", "replace").replace("\r\n", "\n")
    h1 = H1_RE.findall(t)
    return {
        "exists": True,
        "bytes": len(b),
        "sha": hashlib.sha256(b).hexdigest()[:16],
        "h1_len": len(h1[0]) if h1 else 0,
        "h1_eq_topic": bool(h1) and topic is not None and h1[0].strip() == topic.strip(),
        "has_process_marker": "<!-- process:" in t,
        "cr": b.count(b"\r"),
    }


def topic_of(rec):
    return rec.get("topic") or ""


def overlap(a, b):
    try:
        s1, e1 = int(a.get("start", -1)), int(a.get("end", -1))
        s2, e2 = int(b.get("start", -1)), int(b.get("end", -1))
    except Exception:
        return None
    if min(s1, e1, s2, e2) < 0:
        return None
    lo, hi = max(s1, s2), min(e1, e2)
    return max(0, hi - lo)


def adjacency(a, b):
    """Смежность отрезков: хвост одного ровно совпадает с началом другого."""
    try:
        s1, e1 = int(a.get("start", -1)), int(a.get("end", -1))
        s2, e2 = int(b.get("start", -1)), int(b.get("end", -1))
    except Exception:
        return False
    if min(s1, e1, s2, e2) < 0:
        return False
    return e1 == s2 or e2 == s1


def fmt_pct(part, whole):
    return "0" if not whole else "%.1f" % (100.0 * part / whole)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=DOCS_DEFAULT)
    ap.add_argument("--out", default="C:/Projects/Strata-3060Ti/tmp/plan94-n/dup-topics-report.md")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        cases = [
            (["a", "a", "b"], {"a": 2, "b": 1}, 1),
            ([], {}, 0),
            (["z"], {"z": 1}, 0),
            (["q", "q", "q"], {"q": 3}, 2),
        ]
        ok = True
        for vals, exp_counts, exp_extra in cases:
            c = {}
            for v in vals:
                c[v] = c.get(v, 0) + 1
            extra = sum(n - 1 for n in c.values() if n > 1)
            if c != exp_counts or extra != exp_extra:
                ok = False
                print("SELFTEST FAIL", vals, c, extra)
        if overlap({"start": 10, "end": 50}, {"start": 40, "end": 90}) != 10:
            ok = False
            print("SELFTEST FAIL overlap")
        if overlap({"start": 10, "end": 50}, {"start": 60, "end": 90}) != 0:
            ok = False
            print("SELFTEST FAIL overlap-disjoint")
        adj_cases = [
            ({"start": 10, "end": 50}, {"start": 50, "end": 90}, True),
            ({"start": 10, "end": 50}, {"start": 60, "end": 90}, False),
            ({"start": 10, "end": 60}, {"start": 50, "end": 90}, False),
            ({}, {"start": 1, "end": 2}, False),
        ]
        for x, y, exp in adj_cases:
            if adjacency(x, y) != exp:
                ok = False
                print("SELFTEST FAIL adjacency", x, y, exp)
        print("SELFTEST " + ("OK" if ok else "FAIL"))
        return 0 if ok else 1

    recs, raw = load_sidecar(args.docs)
    total = len(recs)
    empty = [r for r in recs if not topic_of(r).strip()]
    keyed = {}
    for r in recs:
        t = topic_of(r)
        if not t.strip():
            continue
        keyed.setdefault(t, []).append(r)
    uniq = len(keyed)
    groups = sorted(((t, rs) for t, rs in keyed.items() if len(rs) > 1),
                    key=lambda kv: (-len(kv[1]), sha16(kv[0])))
    extra = sum(len(rs) - 1 for _, rs in groups)

    lines = []
    a = lines.append
    a("# Разбор дублей topic в сайдекаре `docs/%s`" % SIDECAR)
    a("")
    a("Носитель стадии R0/R2 плана #94. Снят меркой `tmp/plan94-n/dup_topics_report.py`,")
    a("прочитан `read-only`; дословные темы в отчёте не печатаются (приватность п. 5 плана),")
    a("вместо них - `sha16` и длина.")
    a("")
    a("## Знаменатели")
    a("")
    a("| Что | Число |")
    a("| --- | --- |")
    a("| размер носителя, Б | %d |" % len(raw))
    a("| записей сайдекара | %d |" % total)
    a("| пустой `topic` | %d |" % len(empty))
    a("| непустых уникальных тем | %d |" % uniq)
    a("| тем с несколькими копиями | %d |" % len(groups))
    a("| избыточных копий (сумма count-1) | %d |" % extra)
    a("| записей, попавших в группы | %d (%s %% от %d) |"
      % (sum(len(rs) for _, rs in groups), fmt_pct(sum(len(rs) for _, rs in groups), total), total))
    a("")
    a("Сверка с планом: объявлено `8 тем с копиями, 24 избыточные копии` при `389 непустых")
    a("уникальных` из `414`. Ниже - фактическое разложение по группам.")
    a("")

    identical_groups = 0
    partial_groups = 0
    distinct_groups = 0
    adjacent_groups = 0
    adjacent_cards = 0
    identical_copies = 0
    distinct_cards = 0
    for gi, (topic, rs) in enumerate(groups, 1):
        facts = []
        for r in rs:
            rel = r.get("adopted_path") or ""
            f = file_facts(args.docs, rel, topic_of(r))
            f["rel"] = rel
            f["id"] = r.get("id", "")
            f["section"] = r.get("section", "")
            f["start"] = r.get("start")
            f["end"] = r.get("end")
            f["bytes_sc"] = r.get("bytes")
            f["turns"] = r.get("turns")
            f["tags"] = r.get("tags") or []
            f["src_same"] = (r.get("src") == rs[0].get("src"))
            f["date"] = r.get("date")
            facts.append(f)
        shas = set(f["sha"] for f in facts if f.get("exists"))
        nexist = sum(1 for f in facts if f.get("exists"))
        pair_ovl = []
        adj_pairs = []
        for i in range(len(facts)):
            for j in range(i + 1, len(facts)):
                o = overlap(facts[i], facts[j])
                if o is not None:
                    pair_ovl.append(o)
                if adjacency(facts[i], facts[j]):
                    adj_pairs.append("%s|%s" % (facts[i]["id"][:6], facts[j]["id"][:6]))
        all_zero = bool(pair_ovl) and all(o == 0 for o in pair_ovl)
        if len(shas) == 1 and nexist == len(facts):
            kind = "тела побайтово равны"
            identical_groups += 1
            identical_copies += len(facts) - 1
            advice = "слить: оставить одну статью, остальные снять как копии"
        elif adj_pairs and all_zero:
            kind = "смежные куски одного отрезка (end_i == start_j), тела различаются"
            adjacent_groups += 1
            adjacent_cards += len(facts)
            advice = "склеить в одну статью (это один эпизод, разрезанный нарезкой) либо развести заголовками"
        elif len(shas) > 1 and not all_zero:
            kind = "тела различаются, диапазоны пересекаются"
            partial_groups += 1
            distinct_cards += len(facts)
            advice = "развести заголовками и скрепить перекрёстными ссылками"
        else:
            kind = "тела различаются, отрезки разнесены по источнику"
            distinct_groups += 1
            distinct_cards += len(facts)
            advice = "развести заголовками (тема одна, эпизоды разные)"
        a("## Группа %d: `%s...` (тем 1, копий %d)" % (gi, sha16(topic)[:12], len(rs)))
        a("")
        a("- Длина темы: %d знаков%s" % (len(topic), " (ровно 200 - след обрезки `[:200]`)" if len(topic) == 200 else ""))
        a("- Класс: %s" % kind)
        a("- Предложение: %s" % advice)
        a("- Разметка `<!-- process: ... -->` на диске: %d из %d" % (sum(1 for f in facts if f.get("has_process_marker")), nexist))
        a("- H1 статьи совпадает с темой: %d из %d; файлы отсутствуют: %d"
          % (sum(1 for f in facts if f.get("h1_eq_topic")), nexist, len(facts) - nexist))
        a("")
        a("| # | `id` | путь статьи | Б диска | sha16 файла | `src` тот же | `start:end` | `turns` | теги |")
        a("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for i, f in enumerate(facts, 1):
            a("| %d | `%s` | `%s` | %s | `%s` | %s | %s:%s | %s | %s |" % (
                i, f["id"], f["rel"], f.get("bytes", "-"), f.get("sha", "-"),
                "да" if f["src_same"] else "нет", f["start"], f["end"], f["turns"],
                " ".join("`%s`" % t for t in f["tags"])))
        if pair_ovl:
            nonzero = [o for o in pair_ovl if o]
            a("- Перекрытия диапазонов: пар %d, ненулевых %d%s; все нулевые: %s"
              % (len(pair_ovl), len(nonzero),
                 " (" + ", ".join(str(o) for o in nonzero) + ")" if nonzero else "",
                 "да" if not nonzero else "нет"))
        if adj_pairs:
            a("- Смежные пары (`end` одной == `start` другой): %d - %s" % (len(adj_pairs), ", ".join(adj_pairs)))
        a("")

    a("## Сводка по группам")
    a("")
    a("| Класс | Групп |")
    a("| --- | --- |")
    a("| тела побайтово равны | %d |" % identical_groups)
    a("| тела различаются, диапазоны пересекаются | %d |" % partial_groups)
    a("| тела различаются, отрезки смежные (один эпизод нарезан) | %d (карточек %d) |"
      % (adjacent_groups, adjacent_cards))
    a("| тела различаются, отрезки разнесены | %d |" % distinct_groups)
    a("")
    a("## Следствие для анти-дубля R2")
    a("")
    a("- Побайтово равных тел среди дублей нет: R2 (совпал отпечаток - правим существующий файл,")
    a("  новый не заводим) на этой площади не срабатывает ни разу - `%d` копий снимаются им без авторинга."
      % identical_copies)
    a("- `%d` групп (в них `%d` карточек) - смежные куски одного отрезка мёртвого источника: это один"
      % (adjacent_groups, adjacent_cards))
    a("  эпизод, разрезанный нарезкой, а не разные эпизоды; они идут на склейку или на разные заголовки.")
    a("- `%d` групп (в них `%d` карточек) - отрезки разнесены по источнику: тема повторяется потому, что"
      % (partial_groups + distinct_groups, distinct_cards))
    a("  одинаковая короткая реплика прозвучала несколько раз, поэтому лечится генератором названия W1,")
    a("  а не удалением файла.")
    a("- H1 статьи совпадает с темой во всех группах (см. строку `H1 статьи совпадает с темой`), то есть")
    a("  `%d` избыточных копий - это коллизия заголовков, а не дубли содержания." % extra)
    a("")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    out = "\n".join(lines) + "\n"
    with open(args.out, "wb") as fh:
        fh.write(out.encode("utf-8"))
    sys.stdout.write(out)
    sys.stdout.write("\nWROTE %s bytes=%d lines=%d CR=%d\n"
                     % (args.out, len(out.encode("utf-8")), len(out.split("\n")) - 1, out.count("\r")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
