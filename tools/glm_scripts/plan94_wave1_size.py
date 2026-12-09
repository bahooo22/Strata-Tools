"""#94 волна 1: сколько карточек даёт текущий канон и какого они объёма (без записи в канон).

Считает по каталогу логов то же, что считает `distill_jsonl.py --adopt`: годные эпизоды `qualifies()`,
атрибуция по живому `classify`, размер карточки `card_markdown`. Ничего не пишет в `docs`, кроме
указанного JSON-снимка; нужен хозяину как число партии ДО вердикта по форме карточки.

Вызов: python -X utf8 plan94_wave1_size.py --path КАТАЛОГ_ИЛИ_ФАЙЛ [--out ФАЙЛ] [--limit N]
"""
import argparse
import json
import os
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"


def targets(path):
    if os.path.isfile(path):
        return [path]
    out = []
    for dp, dn, fn in os.walk(path):
        dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
        out += [os.path.join(dp, f) for f in sorted(fn) if f.lower().endswith(".jsonl")]
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--wave", default="1")
    args = ap.parse_args()

    sys.path.insert(0, DOCS)
    import distill_jsonl as dj  # noqa: E402

    reg = dj.load_anchors()
    files = targets(args.path)
    rows = []
    lines = 0
    for n, fp in enumerate(files, 1):
        try:
            eps, agg = dj.finalize(fp, reg, args.limit)
        except Exception as exc:  # различаем причины отказа, а не молчим
            print("ОТКАЗ | %s | %s: %s" % (os.path.basename(fp)[:40], type(exc).__name__, str(exc)[:90]))
            continue
        lines += agg.get("lines", 0)
        for e in eps:
            if not dj.qualifies(e):
                continue
            if e.get("boundary") != "ordinary":
                continue
            att = e.get("attribution") or {}
            card = dj.card_markdown(e, reg)
            rows.append({"chunk_id": e["chunk_id"], "project": att.get("project"),
                         "basis": att.get("basis"), "bytes": len(card.encode("utf-8")),
                         "file": os.path.basename(fp)[:36]})
        if n % 10 == 0:
            print("пройдено файлов %d/%d | годных карточек %d" % (n, len(files), len(rows)), flush=True)

    import collections
    byp = collections.Counter(r["project"] for r in rows)
    byb = collections.Counter(r["basis"] for r in rows)
    sizes = sorted((r["bytes"] for r in rows), reverse=True)
    out = {"path": args.path, "files": len(files), "lines": lines, "cards": len(rows),
           "by_project": dict(byp), "by_basis": dict(byb),
           "bytes_total": sum(sizes), "bytes_max": sizes[0] if sizes else 0,
           "bytes_median": sizes[len(sizes) // 2] if sizes else 0,
           "over_cap": sum(1 for s in sizes if s > dj.CARD_MAX_BYTES),
           "rows": rows}
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("ИТОГ: файлов %d | строк %d | карточек %d | байт %d | максимум %d | медиана %d | поверх "
          "потолка %d" % (len(files), lines, len(rows), out["bytes_total"], out["bytes_max"],
                          out["bytes_median"], out["over_cap"]))
    print("по осям: %s" % ", ".join("%s %d" % (k, v) for k, v in byp.most_common()))
    print("по базисам: %s" % ", ".join("%s %d" % (k, v) for k, v in byb.most_common()))
    print("потолок карточки: %d Б" % dj.CARD_MAX_BYTES)
    print("снимок: %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
