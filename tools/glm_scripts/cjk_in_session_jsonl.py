"""Мерка: где в канале появляются восточноазиатские иероглифы - в моём тексте, в аргументах
инструментов или в служебных обёртках платформы. Атрибуция по роли, типу и полю; живые символы не
печатаются (только кодовые точки и счётчик), чтобы протечка не уехала в носитель отчёта.

Один проход по всему файлу: журнал сеанса растёт во время работы, поэтому любые «номера из среза»
между вызовами смещаются - абсолютный индекс снимается в том же проходе, что и контекст.

Запуск: PYTHONUTF8=1 python -X utf8 cjk_in_session_jsonl.py [ФайлЖурнала] [--limit N]
[--group] [--field ПодстрокаПоля]
"""
import argparse
import json
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
DEFAULT = (r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/"
           "b8bd12b8-6374-404d-a27b-d1937edfbc11.jsonl")

ap = argparse.ArgumentParser()
ap.add_argument("jsonl", nargs="?", default=DEFAULT)
ap.add_argument("--field", default="", help="печатать только поля, содержащие эту подстроку (например assistant.message.content)")
ap.add_argument("--limit", type=int, default=12, help="сколько записей печатать (по убыванию CJK)")
ap.add_argument("--group", action="store_true",
                help="сводка по (роль, поле) вместо перебора записей: поля нормализуются без индексов")
a = ap.parse_args()

found = []
total = 0
for n, line in enumerate(pathlib.Path(a.jsonl).read_bytes().decode("utf-8", "replace").splitlines(), 1):
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        continue
    msg = rec.get("message") or {}
    role = rec.get("role") or msg.get("role") or rec.get("type") or "-"
    hits = []

    def walk(node, where):
        if isinstance(node, str):
            cps = CJK.findall(node)
            if cps:
                hits.append((where, len(cps), "".join(sorted({"U+%04X" % ord(c) for c in cps}))[:60],
                             "".join("#" if CJK.match(c) else c for c in node)[:160].replace("\n", " / ")))
        elif isinstance(node, dict):
            for k, v in node.items():
                walk(v, "%s.%s" % (where, k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, "%s[%d]" % (where, i))

    walk(rec, role)
    if hits:
        total += sum(h[1] for h in hits)
        for where, count, codes, masked in hits:
            found.append((n, role, where, count, codes, masked,
                          "обёртка delegated" if "qoder_delegated_input_sources" in json.dumps(rec) else "-"))

print("записей с CJK:", len(found), "| всего иероглифов:", total)
if a.group:
    agg = {}
    for n, role, where, count, codes, masked, wrap in found:
        key = (role, re.sub(r"\[\d+\]", "[]", where).replace(role + ".", "", 1))
        slot = agg.setdefault(key, [0, set(), 0])
        slot[0] += count
        slot[1].add(n)
        slot[2] += 1 if wrap == "обёртка delegated" else 0
    print("групп (роль, поле):", len(agg))
    for (role, where), (count, recs, wrapped) in sorted(agg.items(), key=lambda kv: -kv[1][0]):
        print("роль %-11s | поле %-46s | иероглифов %6d | записей %4d | с обёрткой delegated %4d"
              % (role, where, count, len(recs), wrapped))
    sys.exit(0)
rows = [r for r in found if not a.field
        or a.field in re.sub(r"\[\d+\]", "", r[2]).replace(r[1] + ".", "", 1)]
for n, role, where, count, codes, masked, wrap in sorted(rows, key=lambda r: -r[3])[:a.limit]:
    print("запись %d | роль %-9s | поле %s | иероглифов %d | %s | %s" % (n, role, where, count, wrap, codes))
    print("    контекст (иероглифы -> #): %s" % masked[:120])
