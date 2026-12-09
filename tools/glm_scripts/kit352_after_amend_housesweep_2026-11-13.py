#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Уборка следов message-only amend: артефакт сообщения и хеш внутри меры.

Зачем: после `git commit --amend` хеш верхнего коммита меняется, а в хранилище остаётся
`msg-<старый>.txt` с прежним текстом и скрипт-мера, в которой старый хеш записан в списке
проверяемых. Оба устаревших носителя правятся здесь же, и артефакт переснимается из git, а
не из черновика.

Коды: 0 - всё сошлось, 1 - расхождение (артефакт не равен %B или скан красные),
2 - проверка не состоялась (нет git, нет сканера, %B пустой).
"""
import os
import subprocess
import sys

REPO = r"C:\Projects\Strata-3060Ti\engine"
OLD, NEW = "5c2df2f9", "370c93fa"
STORE = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-13_session"
SCRIPTS = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
LEAK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"


def run(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    rc, body = run("git", "-C", REPO, "log", "-1", "--format=%B", NEW)
    if rc != 0 or not body.strip():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: git log --format=%%B по %s rc=%s" % (NEW, rc))
        return 2
    head_rc, head = run("git", "-C", REPO, "rev-parse", "--short", "HEAD")
    if head.strip() != NEW:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HEAD=%s, ожидался %s" % (head.strip(), NEW))
        return 2

    new_path = os.path.join(STORE, "msg-%s.txt" % NEW)
    old_path = os.path.join(STORE, "msg-%s.txt" % OLD)
    with open(new_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    print("артефакт: %s (%d байт, %d строк)" % (os.path.basename(new_path),
                                                len(body.encode("utf-8")), body.count("\n")))
    if os.path.isfile(old_path):
        with open(old_path, encoding="utf-8") as fh:
            stale = fh.read()
        same = stale == body
        os.replace(old_path, old_path + ".superseded")
        print("прежний msg-%s.txt: текст совпадает=%s -> переименован в .superseded" % (OLD, same))

    patched = 0
    for name in ("kit352_body_check_2026-11-13.py", "kit352_hyphen_check_2026-11-13.py",
                 "kit352_subject_check_2026-11-13.py", "kit352_amend_subject_2026-11-13.py"):
        path = os.path.join(SCRIPTS, name)
        tmp = os.path.join(r"E:/tmp", name)
        for src in (path, tmp):
            if not os.path.isfile(src):
                continue
            with open(src, encoding="utf-8") as fh:
                text = fh.read()
            if OLD not in text:
                continue
            with open(src, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text.replace(OLD, NEW))
            patched += 1
    print("мер с обновлённым хешем: %d" % patched)

    rc_l, out_l = run(sys.executable, "-X", "utf8", LEAK, "--prose", new_path)
    print("leakcheck по артефакту: rc=%s | %s" % (rc_l, out_l.strip().splitlines()[-1:]))
    rc_c, out_c = run("git", "-C", REPO, "log", "--format=%h %s", "origin/main..HEAD")
    print("на пуш:")
    for line in out_c.strip().splitlines():
        print("   " + line)
    ok = rc_l == 0
    print("ИТОГ: носители обновлены" if ok else "ИТОГ: скан красные - чинить до пуша")
    return 0 if ok else 1


sys.exit(main())
