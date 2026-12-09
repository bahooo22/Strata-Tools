"""Неподвижная точка теги-аудита: пересъёмка в отдельный каталог и сравнение по записям.

Мера разделяет три утверждения, которые «воспроизводимость аудита» смешивает:
  (а) детерминизм tools: два прогона подряд на одном дереве дают одни байты кроме штампа;
  (б) неподвижная точка: пересъёмка равна каноническому реестру кроме штампа;
  (в) покрытие гейтом: «--check зелёный» не означает (б), потому что check структурный.

Без явного --manual пересъёмка даёт другой реестр: ручной слой резолвится рядом с реестром
(tag_migrate.py:658-665). Каноническое дерево не меняется: --registry указывает во временный каталог.

Пример:
  python -X utf8 tag_audit_fixed_point.py --docs C:/Projects/Strata-3060Ti/docs --out E:/tmp/fp
  python -X utf8 tag_audit_fixed_point.py --docs ... --out E:/tmp/fp --twice
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

ARTIFACTS = ("article-tags.json", "article-tags.review.json",
             "tag-migration-report.json", "tag-migration-report.md")
STAMP_KEYS = ("updatedAt", "generatedAt", "builtAt")


def sha12(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def differ(a, b):
    n = min(len(a), len(b))
    return sum(1 for i in range(n) if a[i] != b[i]) + abs(len(a) - len(b))


def load(path):
    with open(path, "rb") as fh:
        return json.loads(fh.read().decode("utf-8"))


def compare_json(a, b, limit=6):
    """Поэлементное расхождение для dict- и list-верхнего уровня, штамп не считается."""
    if isinstance(a, dict) and isinstance(b, dict):
        keys = sorted(set(a) | set(b), key=str)
        out = []
        for k in keys:
            if a.get(k) == b.get(k):
                continue
            if k in STAMP_KEYS:
                out.append("штамп %s: %r -> %r" % (k, a.get(k), b.get(k)))
                continue
            va, vb = a.get(k), b.get(k)
            if isinstance(va, dict) and isinstance(vb, dict):
                diff = [p for p in sorted(set(va) | set(vb)) if va.get(p) != vb.get(p)]
                out.append("%s: %d записей из %d (%s)" % (
                    k, len(diff), len(va or {}), ", ".join(str(x) for x in diff[:2])))
            elif isinstance(va, list) and isinstance(vb, list):
                out.append("%s: длина %d -> %d" % (k, len(va), len(vb)))
            else:
                out.append("%s: %r -> %r" % (k, va, vb))
        return out[:limit], len(out)
    if isinstance(a, list) and isinstance(b, list):
        idx = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
        extra = abs(len(a) - len(b))
        if len(a) != len(b):
            return ["длина списка %d -> %d" % (len(a), len(b)), ], 1
        det = []
        for i in idx[:limit]:
            ka = (a[i] or {}).get("path") if isinstance(a[i], dict) else None
            det.append("[%d] %s" % (i, ka))
        return det, len(idx)
    return ["разная верхняя структура: %s -> %s" % (type(a).__name__, type(b).__name__)], 1


def run_write(docs, out, manual):
    os.makedirs(out, exist_ok=True)
    reg = os.path.join(out, "article-tags.json")
    cmd = ["python", "-X", "utf8", "tag_migrate.py", "--write", "--registry", reg]
    if manual:
        cmd += ["--manual", manual]
    p = subprocess.run(cmd, cwd=docs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    for line in text.splitlines():
        if any(k in line for k in ("ручной слой", "записано", "сайдкар", "отчёт", "сводка")):
            print("   " + line.strip())
    return p.returncode


def tag_diffs(a, b):
    """Пути, у которых разошёлся список тегов, с приращением по ключам."""
    ta, tb = a.get("tags", {}), b.get("tags", {})
    rows = []
    for p in sorted(set(ta) & set(tb)):
        if ta[p] != tb[p]:
            rows.append((p, sorted(set(tb[p]) - set(ta[p])), sorted(set(ta[p]) - set(tb[p]))))
    for p in sorted(set(ta) ^ set(tb)):
        rows.append((p, ["НЕТ В ОДНОМ ИЗ ФАЙЛОВ"], []))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--twice", action="store_true", help="второй прогон для проверки детерминизма")
    ap.add_argument("--no-manual", action="store_true")
    ap.add_argument("--show", type=int, default=8, help="сколько расходящихся путей печатать")
    args = ap.parse_args()

    manual = None
    if not args.no_manual:
        cand = os.path.join(args.docs, "article-tags.manual.json")
        if os.path.isfile(cand):
            manual = cand
        else:
            print("ВНИМАНИЕ: %s не найден - пересъёмка сойдёт без ручного слоя и даст другой реестр"
                  % cand)

    rc = run_write(args.docs, args.out, manual)
    print("пересъёмка rc=%d" % rc)

    print("\n=== (б) канон против пересъёмки ===")
    bad = 0
    for name in ARTIFACTS:
        a, b = os.path.join(args.docs, name), os.path.join(args.out, name)
        if not os.path.isfile(b):
            print("%-28s не создан пересъёмкой" % name)
            bad += 1
            continue
        ba, bb = open(a, "rb").read(), open(b, "rb").read()
        note = ""
        if ba != bb and name.endswith(".json"):
            det, n = compare_json(load(a), load(b))
            note = " | %d групп: %s" % (n, "; ".join(det))
        elif ba != bb:
            i = next((k for k in range(min(len(ba), len(bb))) if ba[k] != bb[k]), -1)
            if i >= 0:
                note = " | канон %r || пересъёмка %r" % (
                    ba[max(0, i - 20):i + 26].decode("utf-8", "replace"),
                    bb[max(0, i - 20):i + 26].decode("utf-8", "replace"))
        print("%-28s канон %9d %s | пересъёмка %9d %s | побайтово %-5s | differing %d%s" % (
            name, len(ba), sha12(a), len(bb), sha12(b), ba == bb, differ(ba, bb), note))
        if ba != bb:
            bad += 1

    rows = tag_diffs(load(os.path.join(args.docs, "article-tags.json")),
                     load(os.path.join(args.out, "article-tags.json")))
    print("\nзаписей tags с расхождением: %d из %d" % (len(rows), len(load(os.path.join(
        args.docs, "article-tags.json")).get("tags", {}))))
    for p, add, rem in rows[:args.show]:
        print("   %-70s +%s -%s" % (p[:70], add, rem))

    if args.twice:
        out2 = args.out.rstrip("/\\") + "2"
        print("\n=== (а) детерминизм: второй прогон в %s ===" % out2)
        run_write(args.docs, out2, manual)
        for name in ARTIFACTS:
            a, b = os.path.join(args.out, name), os.path.join(out2, name)
            ba, bb = open(a, "rb").read(), open(b, "rb").read()
            same = ba == bb
            note = ""
            if not same and name.endswith(".json"):
                det, n = compare_json(load(a), load(b), limit=3)
                note = " | " + "; ".join(det)
            print("%-28s побайтово %-5s | differing %d%s" % (name, same, differ(ba, bb), note))

    print("\nартефактов с расхождением против канона: %d из %d (штамп сборки учитывается)" % (
        bad, len(ARTIFACTS)))
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
