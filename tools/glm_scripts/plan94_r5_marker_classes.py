"""#94 R5: разложение 1676 вхождений по классам маркеров и по форме (в шаблоне / вне).

Мера не заводит свой словарь маркеров: импортирует `_marker_rows` и `_priv_labels` живого
`build_manifest.py`, поэтому печатает ровно те же классы, что и гейт `--privacy --corpus`.

Вызов: python -X utf8 plan94_r5_marker_classes.py [--docs КАНОН] [--corpus-out ЛОГ]
ЛОГ - вывод `build_manifest.py --privacy --corpus`, из него берутся пути тел.
"""
import argparse
import collections
import os
import re
import sys

DEFAULT_DOCS = r"C:/Projects/Strata-3060Ti/docs"
RE_BODY = re.compile(r"^тело \.md: (.+?) \| носителей\s+(\d+) \| маркеров\s+(\d+) "
                     r"\| в прежнем шаблоне\s+(\d+) \| вне\s+(\d+)$", re.M)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=DEFAULT_DOCS)
    ap.add_argument("--corpus-out", default=os.path.join(DEFAULT_DOCS, "..", "tmp", "plan94-n",
                                                         "r5-privacy", "corpus-r35.out"))
    args = ap.parse_args()

    sys.path.insert(0, args.docs)
    import build_manifest as bm  # noqa: E402

    log = open(args.corpus_out, encoding="utf-8").read()
    rows = RE_BODY.findall(log)
    if not rows:
        print("СБОЙ: в логе нет строк вида «тело .md:» - мера не состоялась", file=sys.stderr)
        return 2
    paths = [r[0].strip().strip("`") for r in rows]
    print("путей в логе: %d" % len(paths))

    by_class = collections.Counter()
    by_class_form = collections.defaultdict(collections.Counter)
    per_file = []
    missing = 0
    for rel in paths:
        full = os.path.join(args.docs, rel)
        if not os.path.isfile(full):
            alt = os.path.join(os.path.dirname(args.docs), rel)
            full = alt if os.path.isfile(alt) else ""
        if not full:
            missing += 1
            continue
        text = open(full, encoding="utf-8", errors="replace").read()
        local = 0
        for label, total, inside, outside in bm._marker_rows(text):
            by_class[label] += total
            by_class_form[label]["в шаблоне"] += inside
            by_class_form[label]["вне шаблона"] += outside
            local += total
        per_file.append((rel, local))

    total = sum(by_class.values())
    inside = sum(c["в шаблоне"] for c in by_class_form.values())
    print("прочитано файлов: %d | отсутствует: %d | вхождений: %d | в шаблоне %d | вне %d"
          % (len(per_file), missing, total, inside, total - inside))
    print("база гейта: 118 файлов, 1676 вхождений")
    for label, n in by_class.most_common():
        f = by_class_form[label]
        print("  %-18s %5d | в шаблоне %4d | вне %4d" % (label, n, f["в шаблоне"], f["вне шаблона"]))
    per_file.sort(key=lambda x: -x[1])
    print("топ-10 файлов:", ", ".join("%s (%d)" % (p.split("/")[-1][:44], n) for p, n in per_file[:10]))
    print("файлов с 5+ вхождениями: %d | с 1-4: %d"
          % (sum(1 for _p, n in per_file if n >= 5), sum(1 for _p, n in per_file if 1 <= n <= 4)))
    if total != 1676:
        print("ВНИМАНИЕ: сумма классов %d не равна числу гейта 1676 - знаменатели разошлись" % total)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
