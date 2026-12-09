#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка тел двух незапушенных коммитов перед пушем.

Зачем: тело коммита не видно ни в одном diff, а после пуша его уже не поправить без
переписывания истории. Пуш унесёт в историю и цифры (+N/-M), и любую утечку символов,
поэтому обе мерки снимаются ДО пуша: сверитель цифр по фактическому numstat коммита и
leakcheck по телу.

Коды: 0 - замечаний нет ни по одной позиции, 1 - есть замечания, 2 - проверка не состоялась
(нет тела, нет git, сканер не запустился). rc каждой команды снимается напрямую из
subprocess, а не из пайпа.
"""
import os
import subprocess
import sys

REPO = r"C:\Projects\Strata-3060Ti\engine"
COMMITS = ["4bb19cc5", "370c93fa"]
CHECKER = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py"
LEAK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT_DIR = r"E:/tmp"


def run(args, **kw):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.update(kw.pop("env", {}))
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, **kw)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    if not os.path.isfile(CHECKER) or not os.path.isfile(LEAK):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет одной из мер - %s / %s" % (CHECKER, LEAK))
        return 2
    verdict = 0
    for sha in COMMITS:
        rc, body = run(["git", "-C", REPO, "log", "-1", "--format=%B", sha])
        if rc != 0:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git log по %s -> rc=%s %s" % (sha, rc, body.strip()[:200]))
            return 2
        if not body.strip():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тело %s пустое" % sha)
            return 2
        path = os.path.join(OUT_DIR, "body_%s.txt" % sha)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
        rc_show, stat = run(["git", "-C", REPO, "show", "--numstat", "--format=", sha])
        n_files = sum(1 for l in stat.splitlines() if l.strip())
        print("=== %s: тело %d строк, %d символов, файлов в numstat %d ==="
              % (sha, body.count("\n"), len(body), n_files))

        rc1, out1 = run([sys.executable, "-X", "utf8", CHECKER, REPO, path, sha])
        print("-- сверитель цифр: rc=%s" % rc1)
        for line in out1.strip().splitlines():
            print("   " + line)
        rc2, out2 = run([sys.executable, "-X", "utf8", LEAK, "--prose", path])
        print("-- leakcheck по телу: rc=%s" % rc2)
        for line in out2.strip().splitlines()[-8:]:
            print("   " + line)
        for rc, label in ((rc1, "цифры"), (rc2, "утечки")):
            if rc == 2:
                print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s по %s вернул 2" % (label, sha))
                return 2
            if rc != 0:
                print("ЗАМЕЧАНИЯ: %s по %s" % (label, sha))
                verdict = 1
    print("ИТОГ: замечаний нет" if verdict == 0 else "ИТОГ: есть замечания")
    return verdict


sys.exit(main())
