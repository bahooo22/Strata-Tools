#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка subject незапушенных коммитов той же мерой, что и тела.

Зачем: прежняя проверка снималась по `git log --format=%B`, то есть по телу без заголовка.
Заголовок - вторая поверхность публичной истории: он попадает в `git log --oneline`, в
список коммитов GitHub и в README-таблицы. Гиброн вида «латиница-кириллица» в заголовке
мера не видела вовсе.

Коды: 0 - чисто, 1 - находки, 2 - проверка не состоялась (нет git, нет сканера, пустой вход).
"""
import os
import subprocess
import sys

REPO = r"C:\Projects\Strata-3060Ti\engine"
COMMITS = ["4bb19cc5", "370c93fa"]
LEAK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
OUT = r"E:/tmp"


def run(args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    if not os.path.isfile(LEAK):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет сканера %s" % LEAK)
        return 2
    verdict = 0
    for sha in COMMITS:
        rc, subj = run(["git", "-C", REPO, "log", "-1", "--format=%s", sha])
        if rc != 0 or not subj.strip():
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: subject %s rc=%s" % (sha, rc))
            return 2
        subj = subj.strip()
        path = os.path.join(OUT, "subject_%s.txt" % sha)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(subj + "\n")
        rc2, out2 = run([sys.executable, "-X", "utf8", LEAK, "--prose", path])
        print("%s: %d символов, скан rc=%s | %s" % (sha, len(subj), rc2, subj))
        for line in out2.strip().splitlines()[-6:]:
            print("   " + line)
        if rc2 == 2:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: скан вернул 2 по %s" % sha)
            return 2
        if rc2 != 0:
            verdict = 1
        # отдельная мера на склейку латиницы и кириллицы внутри одного слова
        if any(1 for i, ch in enumerate(subj) if ch == '-' and
               i and subj[i - 1].isascii() and subj[i - 1].isalpha() and
               i + 1 < len(subj) and not ord(subj[i + 1]) < 0x370):
            print("   НАХОДКА: латиница-дефис-кириллица в одном слове")
            verdict = 1
    print("ИТОГ: замечаний нет" if verdict == 0 else "ИТОГ: есть замечания")
    return verdict


sys.exit(main())
