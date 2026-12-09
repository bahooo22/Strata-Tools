"""#94 шаг 1: пересъём инвентарного леджера (каталоги, файлы, байты, свежие mtime) без канона.

Мера переиспользует живую `inventory()` из `distill_jsonl.py`, пишет КАНДИДАТ в указанный файл и
печатает таблицу расхождений с committed-леджером. Боевой `meta/distill-ledger-*.files.json` не трогается:
перенос в канон - отдельный ход A со страховкой. Поле `diskSha` остаётся `null`: оно считается только
полным потоковым обходом (шаг 6 плана), и здесь честно не подставляется.

Вызов: python -X utf8 plan94_ledger_reshoot.py --out ФАЙЛ_КАНДИДАТА [--docs КАНОН]
"""
import argparse
import json
import os
import sys
import time

DEFAULT_DOCS = r"C:/Projects/Strata-3060Ti/docs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--docs", default=DEFAULT_DOCS)
    args = ap.parse_args()

    sys.path.insert(0, args.docs)
    import distill_jsonl as dj  # noqa: E402

    ledger_path = os.path.join(args.docs, "meta", "distill-ledger-2026-12-03.files.json")
    if not os.path.isfile(ledger_path):
        print("СБОЙ: леджер не найден - сравнение не состоялось", file=sys.stderr)
        return 2
    base = json.load(open(ledger_path, encoding="utf-8"))
    base_rows = {r.get("catalog"): r for r in base.get("rows", [])}

    cats = dj.inventory(dj.DEFAULT_LOGS)
    with_jsonl = [c for c in cats if c["jsonlFiles"]]
    print("снято: каталогов %d | с .jsonl %d | файлов %d | байт %d"
          % (len(cats), len(with_jsonl), sum(c["jsonlFiles"] for c in cats),
             sum(c["jsonlBytes"] for c in cats)))
    print("леджер: каталогов %d | с .jsonl %d | файлов %d | байт %d"
          % (base["counts"]["catalogsTotal"], base["counts"]["catalogsWithJsonl"],
             base["counts"]["jsonlFiles"], base["counts"]["jsonlBytes"]))

    rows, added, changed, touched, same = [], 0, 0, 0, 0
    for c in cats:
        old = base_rows.get(c["catalog"])
        row = dict(c)
        row.setdefault("resumeOffset", None)
        row["diskSha"] = None
        if not c["jsonlFiles"]:
            row["class"] = "no-jsonl"      # строки леджера нет по построению: в rows только 39
            continue
        if not old:
            added += 1
            row["class"] = "new-catalog"
        elif old.get("jsonlFiles") != c["jsonlFiles"] or old.get("jsonlBytes") != c["jsonlBytes"]:
            changed += 1
            row["class"] = "size-changed"
        elif old.get("newestMtime") != c.get("newestMtime"):
            touched += 1
            row["class"] = "mtime-changed"
        else:
            same += 1
            row["class"] = "unchanged"
        rows.append(row)

    print("новых каталогов с .jsonl: %d | размер изменился: %d | только свежие mtime: %d | "
          "неизменных: %d" % (added, changed, touched, same))
    for r in sorted((x for x in rows if x["class"] in ("new-catalog", "size-changed", "mtime-changed")),
                    key=lambda x: -(x["jsonlBytes"] or 0))[:12]:
        old = base_rows.get(r["catalog"], {})
        print("  %-56s | файлов %4s → %4d | байт %14s → %14d | %s"
              % (r["catalog"][:56], old.get("jsonlFiles", "нет"), r["jsonlFiles"],
                 old.get("jsonlBytes", "нет"), r["jsonlBytes"], r["class"]))

    out = {
        "schemaVersion": base.get("schemaVersion", 1),
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "basis": "план #94 LOG-DISTILL-94, шаг 1 (пересъём меры glm/scripts/plan94_ledger_reshoot.py)",
        "scope": base.get("scope", ""),
        "rowTemplate": base.get("rowTemplate", {}),
        "counts": {
            "catalogsTotal": len(cats),
            "catalogsWithJsonl": len(with_jsonl),
            "catalogsWithoutJsonl": len(cats) - len(with_jsonl),
            "jsonlFiles": sum(c["jsonlFiles"] for c in cats),
            "jsonlBytes": sum(c["jsonlBytes"] for c in cats),
        },
        "rows": rows,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("кандидат: %s (%d строк, %d Б)"
          % (args.out, len(rows), os.path.getsize(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
