#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""piece24_tree_identity: в каком дереве стенда реально идёт съёмка пары `ssd-cw`.

Находка: предполётная строка носителя в `E:/tmp/ssd-cw-1.err.txt` называет exe из
`E:/eXample/Documents/Source/Github/Strata-3060Ti/...` и `engine_commit 7a546bad8`, тогда как
приёмка куска 2 снимала головы стенда `C:/Projects/Strata-3060Ti` (llama `2ba6f5c83`) и двигателя
`6d81f011a`. Проверяю без всякого GPU: (1) это одно дерево через ссылку или два независимых,
(2) головы engine/llama в каждом, (3) какой корень подставляет сам `bench_dialog.py` и какой путь
по умолчанию у `--bin`, (4) существует ли коммит `7a546bad8` и где.

Коды: 0 - расхождений нет (одно дерево), 1 - дерева разные (съёмку надо перепривязать),
2 - проверка не состоялась.
"""
import json
import os
import subprocess
import sys

TREES = {
    "C (стенд)": r"C:\Projects\Strata-3060Ti",
    "E (Github)": r"E:\eXample\Documents\Source\Github\Strata-3060Ti",
}
COMMITS = ("7a546bad8", "6d81f011a", "2ba6f5c83", "49a5e3c3d")


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def head_of(repo):
    if not os.path.isdir(repo):
        return "НЕТ КАТАЛОГА"
    rc, sha, err = git(repo, "rev-parse", "--short", "HEAD")
    if rc != 0:
        return "не репозиторий/ошибка: %s" % (err[:80] or sha[:80])
    _, subj, _ = git(repo, "log", "-1", "--format=%s")
    _, date, _ = git(repo, "log", "-1", "--format=%ad", "--date=format:%d.%m %H:%M")
    _, branch, _ = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return "%s  [%s] %s (%s)" % (sha, branch, subj[:60], date)


def gitdir_of(repo):
    rc, out, _ = git(repo, "rev-parse", "--absolute-git-dir")
    return out if rc == 0 else "?"


def main():
    print("== 1. Происхождение путей (ссылка или независимые деревья) ==")
    same = True
    for label, root in TREES.items():
        if not os.path.isdir(root):
            print("  %-10s %s : НЕТ КАТАЛОГА" % (label, root))
            same = False
            continue
        real = os.path.realpath(root)
        islink = os.path.islink(root)
        st = os.stat(root)
        reparse = bool(getattr(st, "st_file_attributes", 0) & 0x400)
        print("  %-10s %s" % (label, root))
        print("             realpath=%s  islink=%s  reparse=%s" % (real, islink, reparse))
    for name in ("engine", "llama.cpp", os.path.join("engine", "third_party", "llama.cpp")):
        rows = {}
        for label, root in TREES.items():
            p = os.path.join(root, name)
            rows[label] = (gitdir_of(p) if os.path.isdir(p) else "нет каталога")
        print("  git-дир %-32s C=%s" % (name, rows["C (стенд)"]))
        print("  %38s E=%s" % ("", rows["E (Github)"]))
        if rows["C (стенд)"] != rows["E (Github)"]:
            same = False

    print()
    print("== 2. Головы ==")
    for name in ("engine", "llama.cpp", os.path.join("engine", "third_party", "llama.cpp"),
                 os.path.join("engine", "third_party", "strata-llama")):
        for label, root in TREES.items():
            print("  %-10s %-34s %s" % (label, name, head_of(os.path.join(root, name))))

    print()
    print("== 3. Где живут проверяемые коммиты ==")
    for sha in COMMITS:
        where = []
        for name in ("engine", "llama.cpp", os.path.join("engine", "third_party", "llama.cpp")):
            for label, root in TREES.items():
                repo = os.path.join(root, name)
                if not os.path.isdir(repo):
                    continue
                rc, t, _ = git(repo, "cat-file", "-t", sha)
                if rc == 0:
                    _, one, _ = git(repo, "log", "-1", "--format=%h %ad %s", "--date=format:%d.%m", sha)
                    where.append("%s/%s: %s" % (label.split()[0], os.path.basename(name) or name, one[:70]))
        print("  %-10s %s" % (sha, " | ".join(where) if where else "ни в одном из проверенных репозиториев"))

    print()
    print("== 4. Что подставляет сам носитель замера ==")
    for label, root in TREES.items():
        bench = os.path.join(root, "docs", "scripts", "research", "bench_dialog.py")
        if not os.path.isfile(bench):
            print("  %-10s %s : НЕТ" % (label, bench))
            continue
        text = open(bench, encoding="utf-8", errors="replace").read()
        keys = [ln.strip() for ln in text.splitlines()
                if ("ROOT" in ln or "STAND" in ln or "default=" in ln and "bin" in ln.lower()
                    or "engine_commit" in ln or "llama_commit" in ln or "--bin" in ln)
                and not ln.strip().startswith("#")]
        print("  %-10s %s (%d Б)" % (label, bench, os.path.getsize(bench)))
        for k in keys[:18]:
            print("             | %s" % k[:150])
        h = subprocess.run([sys.executable, "-c",
                            "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest()[:12])",
                            bench], capture_output=True, text=True).stdout.strip()
        print("             sha256(12)=%s" % h)

    print()
    print("== 5. Журналы пары (кто их писал) ==")
    for tag in ("ssd-cw-1", "ssd-cw-2"):
        for suf in (".jsonl", ".err.txt"):
            p = os.path.join(r"E:\tmp", tag + suf)
            if os.path.isfile(p):
                sz = os.path.getsize(p)
                print("  %s: %d Б" % (p, sz))
                if sz and sz < 4000:
                    for ln in open(p, encoding="utf-8", errors="replace").read().splitlines():
                        print("      | %s" % ln[:220])
            else:
                print("  %s: НЕТ" % p)

    print()
    if same:
        print("ИТОГ: дерево одно (или git-диры совпадают) - расхождений нет")
        raise SystemExit(0)
    print("ИТОГ: деревья РАЗНЫЕ - съёмка идёт не в том стенде, что приёмка пуша; перепривязать")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
