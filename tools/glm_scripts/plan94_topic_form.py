"""Форма поля topic в сайдекаре docs/inbox-index.js: мера для вердикта по ОТ-2 (план #94).

Слой A хранит тему как public_text(первая строка реплики)[:200] (parse_inbox.py:473, :525).
Если это так, отпечаток привязки R0 обязан применять те же два шага, иначе он не совпадёт
ни с одной из 414 статей. Мера печатает признаки, по которым это видно.

Режимы: --report (по сайдекару), --selftest (канарейки на синтетике).
"""

import argparse
import json
import os
import re
import sys

SI = r"C:/Projects/Strata-3060Ti/docs/inbox-index.js"
sys.stdout.reconfigure(encoding="utf-8")


def entries():
    raw = open(SI, encoding="utf-8").read()
    m = re.search(r"window\.STRATA_INBOX\s*=\s*(\[.*\])\s*;?\s*$", raw, re.S)
    if not m:
        m = re.search(r"=\s*(\[.*\])\s*;?\s*$", raw, re.S)
    data = json.loads(m.group(1))
    return [e for e in data if isinstance(e, dict) and "topic" in e], len(data)


CARRIERS = ["inbox-index.js", "article-tags.json", "charts-data.js", "process-index.js",
            "projects.js", "manifest.js", "data.js"]


def carriers():
    """Маркеры приватности в сайдекарных носителях (план считал их чистыми без съёмки)."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    import plan94_privacy_shapes as pps
    needles = {"user": pps.USER, "Users": "Users", "home": os.environ.get("USERPROFILE", "")}
    for name in CARRIERS:
        path = os.path.join(pps.DOCS, name)
        if not os.path.exists(path):
            print(f"{name:18} | носителя нет")
            continue
        res, size = pps.scan(path, needles)
        cells = "  ".join(f"{k}: {v[0]} (внутри {v[1]} / вне {v[2]})" for k, v in res.items())
        print(f"{name:18} | {size:9} Б | {cells}")
    return 0


def report():
    rows, total = entries()
    lens = [len(e["topic"]) for e in rows]
    print(f"записей в файле: {total}  с полем topic: {len(rows)}")
    print(f"длина topic: мин {min(lens)}  медиана {sorted(lens)[len(lens)//2]}  макс {max(lens)}")
    print(f"ровно 200 знаков (след обрезки [:200]): {sum(1 for x in lens if x == 200)}")
    print(f"больше 200 (значит шага [:200] нет): {sum(1 for x in lens if x > 200)}")
    print(f"с перевалом строки (значит first-line не применён): {sum(1 for e in rows if chr(10) in e['topic'])}")
    print(f"с ведущим/концевым пробелом (значит strip() не применён): "
          f"{sum(1 for e in rows if e['topic'] != e['topic'].strip())}")
    print(f"с обратными кавычками внутри (след filenames-обёртки): "
          f"{sum(1 for e in rows if chr(96) in e['topic'])}")
    hits = re.findall(r"[A-Za-z]:[\\/]", " ".join(e["topic"] for e in rows))
    print(f"живых путей вида диск-разделитель в topic: {len(hits)} (0 = sanitiser применён)")
    return 0


def selftest():
    cases = [("первая строка длинного текста " * 30, True), ("короткая", False)]
    bad = 0
    for text, expect_long in cases:
        first = text.split("\n")[0].strip()[:200]
        got = len(first) == 200
        ok = got == expect_long
        bad += not ok
        print(("OK  " if ok else "РАСХОЖДЕНИЕ") + f" | шагомер [:200] даёт обрезку {got} (ожидалось {expect_long})")
    print("SELFTEST:", "PASS" if bad == 0 else f"FAIL ({bad})")
    return 0 if bad == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--carriers", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.carriers:
        return carriers()
    if a.report:
        return report()
    print("укажите --report или --selftest")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
