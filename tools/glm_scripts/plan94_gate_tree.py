"""Подготовка измерительного дерева приёмки #94 и контроль воспроизводимости гейта.

Порядок:
1) починка mtime файла, который я вернула к HEAD-блобу (поле `date` в каталоге строится по mtime);
2) контроль базы: `build_manifest.py --check` обязан дать rc=0 на дереве HEAD;
3) наложение зарегистрированного носителя r8 (`git -c core.autocrlf=false apply`);
4) побайтовая сверка результата с рабочим деревом канона `C:/Projects/Strata-3060Ti/docs`;
5) пересборка каталога в копи и повторный `--check`.

Запуск: python -X utf8 plan94_gate_tree.py [--skip-canonical-compare]
"""

import datetime as dt
import hashlib
import os
import re
import subprocess
import sys

CANON = "C:/Projects/Strata-3060Ti/docs"
TREE = "C:/Projects/Strata-3060Ti/tmp/plan94-acc4"
PATCH = ("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/"
         "tasks/LOG-DISTILL-94/PATCH.diff")
REVERTED = ["build_manifest.py", "manifest.js", "projects.js", "split_chat_export.py"]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    return p.returncode, out


def main():
    # 1) mtime: поле date в каталоге берётся из времени файла, а не из git
    data = open(os.path.join(TREE, "data.js"), encoding="utf-8").read()
    m = re.search(r'"path": "split_chat_export\.py",.*?"date": "(\d{4}-\d{2}-\d{2})"', data, re.S)
    if m:
        day = m.group(1)
        y, mo, d = (int(x) for x in day.split("-"))
        stamp = dt.datetime(y, mo, d, 12, 0, 0).timestamp()
        os.utime(os.path.join(TREE, "split_chat_export.py"), (stamp, stamp))
        print("mtime split_chat_export.py -> %s (из поля date каталога)" % day)
    else:
        print("поле date для split_chat_export.py не найдено, mtime не тронут")

    # 2) контроль базы
    rc, out = run([sys.executable, "-X", "utf8", "build_manifest.py", "--check"], cwd=TREE)
    keys = [l for l in out.splitlines()
            if any(k in l for k in ("TAGS OK", "PAYLOAD OK", "ОТСТАЛ", "CHECK FAILED", "документов в data.js"))]
    print("=== контроль базы (HEAD без носителя): rc=%d" % rc)
    for l in keys:
        print("   ", l)

    # 3) носитель: numstat из diff + применение
    raw = open(PATCH, "rb").read()
    files = re.findall(rb"^diff --git a/(\S+) b/(\S+)$", raw, re.M)
    adds = subs = 0
    per = {}
    cur = None
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith("diff --git "):
            cur = line.split(" b/")[-1]
            per[cur] = [0, 0]
        elif cur and line.startswith("+") and not line.startswith("+++"):
            per[cur][0] += 1
            adds += 1
        elif cur and line.startswith("-") and not line.startswith("---"):
            per[cur][1] += 1
            subs += 1
    print("=== носитель r8: %d Б, sha %s, CR %d, секций %d, строк %d" % (
        len(raw), sha(PATCH), raw.count(b"\r"), len(per), raw.count(b"\n")))
    for f, (a, s) in sorted(per.items()):
        print("    %-32s +%d/-%d" % (f, a, s))
    print("    SUM +%d/-%d" % (adds, subs))

    rc, out = run(["git", "-c", "core.autocrlf=false", "apply", "--check", PATCH], cwd=TREE)
    print("=== git apply --check: rc=%d %s" % (rc, out.strip()[:200]))
    if rc:
        return 1
    rc, out = run(["git", "-c", "core.autocrlf=false", "apply", "--stat", "--numstat", PATCH], cwd=TREE)
    print("=== git apply --numstat: rc=%d" % rc)
    print(out.strip()[:600])

    rc, out = run(["git", "-c", "core.autocrlf=false", "apply", PATCH], cwd=TREE)
    print("=== применение: rc=%d %s" % (rc, out.strip()[:200]))

    # 4) сверка с рабочим деревом канона
    print("=== побайтовая сверка с каноническим рабочим деревом")
    for f in sorted(per):
        a = os.path.join(TREE, f)
        b = os.path.join(CANON, f)
        ea, eb = os.path.isfile(a), os.path.isfile(b)
        if not ea or not eb:
            print("    %-32s копия=%s канон=%s" % (f, ea, eb))
            continue
        ta, tb = open(a, "rb").read(), open(b, "rb").read()
        print("    %-32s равны=%s | копия %d Б CR %d sha %s | канон %d Б CR %d sha %s" % (
            f, ta == tb, len(ta), ta.count(b"\r"), sha(a), len(tb), tb.count(b"\r"), sha(b)))

    # 5) пересборка каталога в копии и --check
    rc, out = run([sys.executable, "-X", "utf8", "build_manifest.py"], cwd=TREE)
    print("=== пересборка каталога: rc=%d" % rc)
    print("\n".join(out.splitlines()[:8]))
    rc, out = run([sys.executable, "-X", "utf8", "build_manifest.py", "--check"], cwd=TREE)
    print("=== --check после носителя: rc=%d" % rc)
    for l in out.splitlines():
        if any(k in l for k in ("TAGS", "PAYLOAD", "ОТСТАЛ", "CHECK FAILED", "документов в data.js", "замечание")):
            print("   ", l)
    rc, out = run([sys.executable, "-X", "utf8", "build_manifest.py", "--check-budget"], cwd=TREE)
    print("=== --check-budget: rc=%d | %s" % (rc, " / ".join(out.splitlines()[:3])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
