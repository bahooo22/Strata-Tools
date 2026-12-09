# -*- coding: utf-8 -*-
"""Съёмка пересечения: 32 статьи дублей topic x множество дефектных названий.

Закрывает оговорку плана #94: «вхождение этих 32 статей в множество 679
дефектных названий той же меркой не сверялось, это отдельная съёмка».

Мерка печатает СВОИ числа по четырём признакам п. 10 плана (строчная первая
буква, длиннее 90, хвост «?», короче 12) в двух базисах — по всем записям
каталога (база плана: 679 из 1231) и только по md (знаменатель цели: 925).
Признак «строчная» считается ДВУМЯ определениями, потому что база плана с ними
расходится: `alpha` — первая буква заголовка (прежняя съёмка этой меры),
`firstchar` — первый символ, если он буква. Пересечение с группами дублей
печатается для обоих определений, чтобы вывод не держался на выборе меры.

Приватность п. 5: текст заголовка и тема не печатаются, только длина и класс;
наружу идут относительные пути статей, уже опубликованные в каталоге.
"""

import argparse
import hashlib
import json
import os
import re
import sys

DOCS_DEFAULT = "C:/Projects/Strata-3060Ti/docs"
DATA_JS = "data.js"
SIDECAR = "inbox-index.js"

MAX_LEN = 90
MIN_LEN = 12
H1_RE = re.compile(r"^#(?!#)\s*(.*\S)\s*$", re.M)
CLASSES = ("lower", "long", "question", "short")
CYR_START = "\u0400"


def read_text(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    return raw.decode("utf-8", "replace").replace("\r\n", "\n"), raw


def json_array(path, marker):
    text, _ = read_text(path)
    start = text.index(marker)
    lo = text.index("[", start)
    hi = text.rindex("]") + 1
    return json.loads(text[lo:hi])


def first_alpha(s):
    for ch in s:
        if ch.isalpha():
            return ch
    return ""


def lead_alphabet(ch):
    """Кириллица или латиница; пустой символ — other."""
    if not ch or not ch.isalpha() or not ch.islower():
        return "other"
    return "cyr" if ch >= CYR_START else "lat"


def criteria(title, lower_mode="alpha"):
    """Признаки дефекта формы из п. 10 плана; возвращает список имён."""
    hits = []
    t = (title or "").strip()
    lead = first_alpha(t) if lower_mode == "alpha" else (t[:1] if t[:1].isalpha() else "")
    if lead and lead.islower():
        hits.append("lower")
    if len(t) > MAX_LEN:
        hits.append("long")
    if t.endswith("?"):
        hits.append("question")
    if len(t) < MIN_LEN:
        hits.append("short")
    return hits


def rec_path(rec):
    return (rec.get("path") or "").replace("\\", "/").lstrip("./")


def is_md(rec):
    return rec_path(rec).lower().endswith(".md")


def title_of(rec, docs):
    """Заголовок как его видит витрина: поле title, иначе H1 файла, иначе имя."""
    title = (rec.get("title") or "").strip()
    if title:
        return title
    rel = rec_path(rec)
    abs_path = os.path.join(docs, rel.replace("/", os.sep))
    if rel and os.path.isfile(abs_path):
        text, _ = read_text(abs_path)
        m = H1_RE.search(text)
        if m:
            return m.group(1).strip()
    return os.path.basename(rel)


def scan_titles(docs):
    recs = json_array(os.path.join(docs, DATA_JS), "STRATA_DOCS")
    titles = {}
    for rec in recs:
        rel = rec_path(rec)
        if rel:
            titles[rel] = title_of(rec, docs)
    md_set = set(r for r in titles if r.lower().endswith(".md"))
    out = {}
    for mode in ("alpha", "firstchar"):
        defect = {}
        counters = dict((c, 0) for c in CLASSES)
        leads = {"cyr": 0, "lat": 0}
        for rel, title in titles.items():
            hits = criteria(title, mode)
            if not hits:
                continue
            defect[rel] = hits
            for h in hits:
                counters[h] += 1
            if "lower" in hits:
                cls = lead_alphabet(first_alpha(title))
                leads[cls] += 1
        md_defect = dict((k, v) for k, v in defect.items() if k in md_set)
        md_counters = dict((c, 0) for c in CLASSES)
        for hits in md_defect.values():
            for h in hits:
                md_counters[h] += 1
        out[mode] = (defect, counters, md_defect, md_counters, leads)
    return recs, md_set, titles, out


def dup_groups(docs):
    entries = json_array(os.path.join(docs, SIDECAR), "STRATA_INBOX")
    by_topic = {}
    empty = 0
    for ent in entries:
        topic = (ent.get("topic") or "").strip()
        if not topic:
            empty += 1
            continue
        key = hashlib.sha256(topic.encode("utf-8")).hexdigest()[:16]
        by_topic.setdefault(key, []).append(ent)
    groups = dict((k, v) for k, v in by_topic.items() if len(v) > 1)
    return entries, empty, len(by_topic), groups


def entry_path(ent):
    for field in ("adopted_path", "dest", "path"):
        val = (ent.get(field) or "").replace("\\", "/").strip()
        if val:
            return val.lstrip("./")
    return ""


def counters_line(total, counters):
    return "всего " + str(total) + " | строчная: " + str(counters["lower"]) \
        + " | длиннее 90: " + str(counters["long"]) \
        + " | хвост ?: " + str(counters["question"]) \
        + " | короче 12: " + str(counters["short"])


def measure(docs):
    recs, md_set, titles, out = scan_titles(docs)
    entries, empty, uniq_keys, groups = dup_groups(docs)
    dup_paths = []
    seen = set()
    for key in sorted(groups):
        for ent in groups[key]:
            rel = entry_path(ent)
            if rel and rel not in seen:
                seen.add(rel)
                dup_paths.append(rel)
    print("записей каталога:", len(recs), "| из них md:", len(md_set))
    print("записей сайдекара:", len(entries), "| пустых тем:", empty,
          "| непустых уникальных тем:", uniq_keys,
          "| групп с копиями:", len(groups),
          "| записей в группах:", sum(len(v) for v in groups.values()))
    print("уникальных путей в группах дублей:", len(dup_paths))
    for mode in ("alpha", "firstchar"):
        defect, counters, md_defect, md_counters, leads = out[mode]
        inside = [p for p in dup_paths if p in md_defect]
        outside = [p for p in dup_paths if p not in md_defect]
        print("=== определение строчной:", mode, "===")
        print("дефектные по всем записям (база плана 679 из 1231):",
              counters_line(len(defect), counters))
        print("дефектные только md (знаменатель цели 925):",
              counters_line(len(md_defect), md_counters))
        print("строчная по алфавиту первой буквы:", leads)
        print("из 32 в множестве md:", len(inside), "| вне:", len(outside),
              "| доля:", round(100.0 * len(inside) / max(1, len(dup_paths)), 1), "%")
        bycrit = dict((c, 0) for c in CLASSES)
        for p in inside:
            for h in md_defect[p]:
                bycrit[h] += 1
        print("классы внутри пересечения:", counters_line(len(inside), bycrit))
        if mode == "firstchar":
            for p in outside:
                print("  вне множества:", p, "| знаков", len(titles[p]))
            for p in inside:
                print("  в множестве:", p, "|", ",".join(md_defect[p]))
    both = [p for p in dup_paths
            if (p in out["alpha"][2]) == (p in out["firstchar"][2])]
    print("совпадение классификации 32 путей при двух определениях:", len(both),
          "из", len(dup_paths))
    return 0


# Четыре класса дефекта плюс один заведомо чистый вход и два разных определения
# строчной буквы: заголовок с цифры обязан краснеть только в alpha-режиме.
CANARIES = [
    ("Проверка приватности корпуса", set(), set()),
    ("собран пакет из двух ног", {"lower"}, {"lower"}),
    ("Название которое гарантированно превышает порог в девяносто знаков и потому обязано быть красным совсем длинным", {"long"}, {"long"}),
    ("А что будет если оборвать прогон?", {"question"}, {"question"}),
    ("ок", {"lower", "short"}, {"lower", "short"}),
    ("0 жди полного завершения прогона", {"lower"}, set()),
    ("Автоматика", {"short"}, {"short"}),
]


def selftest():
    rc = 0
    for title, want_alpha, want_first in CANARIES:
        got_a = set(criteria(title, "alpha"))
        got_f = set(criteria(title, "firstchar"))
        ok = (got_a == want_alpha and got_f == want_first)
        if not ok:
            rc = 1
        print("canary", "ok" if ok else "FAIL", repr(sorted(want_alpha)),
              "->", repr(sorted(got_a)), "|", repr(sorted(want_first)),
              "->", repr(sorted(got_f)))
    lab = lead_alphabet("ж") == "cyr" and lead_alphabet("a") == "lat"
    print("canary", "ok" if lab else "FAIL", "метки алфавита")
    if not lab:
        rc = 1
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=DOCS_DEFAULT)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        sys.exit(selftest())
    sys.exit(measure(args.docs))


if __name__ == "__main__":
    main()
