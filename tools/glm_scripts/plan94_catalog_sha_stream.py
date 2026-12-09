"""#94 шаг 6: стриминговый обход корпуса - sha256 конкатенации .jsonl каждого каталога.

Носитель плана (`distill_jsonl.py:2745-2747`) пишет в `diskSha` хеш первых 1 МиБ одного файла, тогда
как шаблон леджера обещает конкатенацию каталога (нота №526). Эта мера считает обещанную форму
независимо: файлы идут в порядке имён, чтение потоковое (буфер 4 МиБ), в памяти держится только хеш.

Вызов: python -X utf8 plan94_catalog_sha_stream.py [--logs КАТАЛОГ_ЛОГОВ] [--out ФАЙЛ]
       [--docs КАНОН] [--baseline ЛЕДЖЕР]
"""
import argparse
import hashlib
import json
import os
import sys
import time

BUF = 4 << 20


def catalog_sha(files):
    """Конкатенация файлов в порядке обхода: сначала путь каталога, затем имя файла."""
    h = hashlib.sha256()
    total = 0
    for f in files:
        with open(f, "rb") as fh:
            while True:
                b = fh.read(BUF)
                if not b:
                    break
                h.update(b)
                total += len(b)
    return h.hexdigest(), total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", default=os.path.join(os.path.expanduser("~"), ".qoder", "projects"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--docs", default=r"C:/Projects/Strata-3060Ti/docs")
    ap.add_argument("--baseline", default="")
    args = ap.parse_args()

    base_path = args.baseline or os.path.join(args.docs, "meta",
                                              "distill-ledger-2026-12-03.files.json")
    base = {}
    if os.path.isfile(base_path):
        data = json.load(open(base_path, encoding="utf-8"))
        base = {r.get("catalog"): r for r in data.get("rows", [])}

    rows = []
    t0 = time.time()
    names = sorted(os.listdir(args.logs))
    for name in names:
        d = os.path.join(args.logs, name)
        if not os.path.isdir(d):
            continue
        # порядок и множество файлов обязаны совпадать с живой inventory(): обход рекурсивный,
        # с тем же списком пропуска каталогов и тем же регистронезависимым суффиксом
        files = []
        for dp, dn, fn in os.walk(d):
            dn[:] = [x for x in dn if x not in ("node_modules", "__pycache__")]
            dn.sort()
            for f in sorted(fn):
                if f.lower().endswith(".jsonl"):
                    files.append(os.path.join(dp, f))
        if not files:
            continue
        sha, total = catalog_sha(files)
        row = {"catalog": name, "jsonlFiles": len(files), "jsonlBytes": total, "diskSha": sha}
        old = base.get(name)
        if old:
            row["baselineFiles"] = old.get("jsonlFiles")
            row["baselineBytes"] = old.get("jsonlBytes")
            row["baselineSha"] = old.get("diskSha")
        rows.append(row)
        print("%-58s | файлов %4d | байт %12d | %s | %.0f с"
              % (name[:58], len(files), total, sha[:16], time.time() - t0), flush=True)

    out = {"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "logs": args.logs, "elapsedSec": round(time.time() - t0, 1),
           "catalogs": len(rows),
           "files": sum(r["jsonlFiles"] for r in rows),
           "bytes": sum(r["jsonlBytes"] for r in rows),
           "rows": rows}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("ИТОГ: каталогов %d | файлов %d | байт %d | %.1f с"
          % (out["catalogs"], out["files"], out["bytes"], out["elapsedSec"]))
    diff = [r for r in rows if r.get("baselineFiles") not in (None, r["jsonlFiles"])
            or r.get("baselineBytes") not in (None, r["jsonlBytes"])]
    print("строк леджера с изменившимся числом файлов или байт: %d" % len(diff))
    print("строк леджера с заполненным diskSha (ожидаем 0): %d"
          % sum(1 for r in base.values() if r.get("diskSha")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
