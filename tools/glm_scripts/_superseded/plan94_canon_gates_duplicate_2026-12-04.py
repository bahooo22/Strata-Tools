"""Сводный прогон гейтов #94 на выбранном дереве docs: одним ходом, коды возврата напрямую.

Нужно потому, что гейт реестра механизмов (M) требует пяти чисел в одном отчёте, а до сих пор
каждый гейт снимался отдельным вызовом с пайпом: в пайпе код возврата принадлежит последней
команде, а не сканеру, и «красный» прогон можно было принять за зелёный.

Вызов:
    python -X utf8 plan94_canon_gates.py [--root КАТАЛОГ_DOCS] [--full] [--json ФАЙЛ]
    python -X utf8 plan94_canon_gates.py --selftest

Без --full прогон останавливается на быстрых гейтах (полный pytest идёт отдельным ходом, он
до 90 с). Печатается для каждого гейта: команда, rc, первая строка вердикта. Отказ различается:
носитель не найден / режим не распознан / ненулевой rc.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

DEFAULT_ROOT = pathlib.Path("C:/Projects/Strata-3060Ti/docs")
WORKFLOW = "C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py"
SANDBOX = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox"

GATES = (
    ("manifest check", "build_manifest.py", ["--check"]),
    ("manifest budget", "build_manifest.py", ["--check-budget"]),
    ("manifest links", "build_manifest.py", ["--check-links"]),
    ("manifest privacy", "build_manifest.py", ["--privacy"]),
    ("tags check", "tag_migrate.py", ["--check"]),
    ("distill selftest", "distill_jsonl.py", ["--selftest"]),
    ("distill check", "distill_jsonl.py", ["--check"]),
    ("distill titles", "distill_jsonl.py", ["--check-titles"]),
)
FULL_GATES = (("pytest", None, ["-m", "pytest", "tests", "-q"]),)


def sha12(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()[:12]


def run(cmd, cwd):
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    verdict = ""
    for ln in reversed(lines):
        if any(k in ln for k in ("OK", "FAIL", "PASS", "ПРОВЕРКА", "ОШИБКА", "passed", "failed")):
            verdict = ln
            break
    return proc.returncode, verdict, lines


def head_of(root):
    proc = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(root),
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else "нет git"


def sweep(root, full):
    root = pathlib.Path(root)
    if not root.is_dir():
        print("ДЕРЕВО НЕ НАЙДЕНО: %s" % root)
        return [], 2
    print("дерево: %s | HEAD %s" % (root, head_of(root)))
    rows = []
    for label, carrier, args in list(GATES) + (list(FULL_GATES) if full else []):
        if carrier:
            path = root / carrier
            if not path.is_file():
                rows.append((label, "НЕТ НОСИТЕЛЯ", -1, ""))
                print("%-18s НЕТ НОСИТЕЛЯ: %s" % (label, path))
                continue
            cmd = [sys.executable, "-X", "utf8", str(path)] + args
            stamp = "%s %s" % (carrier, sha12(path))
        else:
            cmd = [sys.executable, "-X", "utf8"] + args
            stamp = "pytest tests"
        rc, verdict, lines = run(cmd, root)
        rows.append((label, rc, stamp, verdict))
        print("%-18s rc=%s | %s | %s | строк вывода %d" % (label, rc, stamp, verdict, len(lines)))
    bad = [row for row in rows if row[1] != 0]
    print("итог: гейтов %d | красных %d" % (len(rows), len(bad)))
    return rows, (1 if bad else 0)


def selftest():
    checks = []
    fake = pathlib.Path("C:/Projects/Strata-3060Ti/docs/__nope__.py")
    checks.append(("отсутствующее дерево даёт rc 2", sweep("C:/Projects/Strata-3060Ti/__nope__", False)[1] == 2))
    checks.append(("носителем мерки служит herself", pathlib.Path(__file__).is_file()))
    checks.append(("проверка на файле, которого нет, честна", not fake.exists()))
    rc, verdict, lines = run([sys.executable, "-c", "print('PAYLOAD OK 1 из 1')"], ".")
    checks.append(("вердикт извлекается из вывода", rc == 0 and verdict == "PAYLOAD OK 1 из 1"))
    ok = all(value for _, value in checks)
    for label, value in checks:
        print("канарейка: %s - %s" % (label, "OK" if value else "FAIL"))
    print("SELFTEST: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--json", default="")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--workflow", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    rows, rc = sweep(args.root, args.full)
    if args.workflow:
        cmd = [sys.executable, "-X", "utf8", WORKFLOW, "validate", "--repo", SANDBOX,
               "--task-id", "LOG-DISTILL-94"]
        wrc, wout, _ = run(cmd, pathlib.Path(SANDBOX).parent)
        print("%-18s rc=%s | %s" % ("workflow validate", wrc, wout.replace("\n", " ")[:120]))
        rows.append(("workflow validate", wrc, "workflow.py", wout))
        rc = rc or (0 if wrc == 0 else 1)
    if args.json:
        pathlib.Path(args.json).write_text(
            json.dumps([{"gate": r[0], "rc": r[1], "carrier": r[2], "verdict": r[3]} for r in rows],
                       ensure_ascii=False, indent=1), encoding="utf-8")
        print("журнал записан: %s" % args.json)
    return rc


if __name__ == "__main__":
    sys.exit(main())
