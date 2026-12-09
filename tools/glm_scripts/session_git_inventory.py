#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инвентарь git-состояния репозиториев и worktree проекта Strata-3060Ti.

Читает только git (status/log/stash/upstream), ничего не меняет.
Печатает Markdown-таблицу и JSON; сохраняет оба файла рядом с --out.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = r"C:\Projects\Strata-3060Ti"
ASKED = ["engine", "engine-fa", "engine-gdn", "engine-sc", "engine-super-dump",
         "llama-master", "harness"]


def run(args, cwd):
    p = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def repo_info(path):
    name = os.path.basename(path)
    rc, top, _ = run(["rev-parse", "--show-toplevel"], path)
    if rc != 0:
        return {"name": name, "path": path, "git": False}
    info = {"name": name, "path": path, "git": True, "top": top.replace("\\", "/")}
    _, branch, _ = run(["rev-parse", "--abbrev-ref", "HEAD"], path)
    if branch == "HEAD":
        _, branch, _ = run(["rev-parse", "--short", "HEAD"], path)
        info["detached"] = True
    info["branch"] = branch
    _, head, _ = run(["rev-parse", "HEAD"], path)
    info["head"] = head
    _, subject, _ = run(["log", "-1", "--format=%s"], path)
    info["subject"] = subject
    _, date, _ = run(["log", "-1", "--format=%cI"], path)
    info["date"] = date
    rc, st, _ = run(["status", "--porcelain=v1", "-uall"], path)
    lines = [l for l in st.splitlines() if l.strip()]
    info["dirty_count"] = len(lines)
    info["dirty"] = lines[:200]
    rc, stash, _ = run(["stash", "list"], path)
    info["stashes"] = [l for l in stash.splitlines() if l.strip()]
    rc, up, _ = run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], path)
    if rc == 0 and up:
        info["upstream"] = up
        _, ab, _ = run(["rev-list", "--left-right", "--count", "HEAD...@{u}"], path)
        info["ahead_behind"] = ab
    else:
        info["upstream"] = ""
        info["ahead_behind"] = ""
    return info


def worktrees(engine_path):
    rc, out, _ = run(["worktree", "list", "--porcelain"], engine_path)
    if rc != 0:
        return []
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                items.append(cur)
            cur = {}
        elif line.startswith("worktree "):
            cur["path"] = line.split(" ", 1)[1]
        elif line.startswith("HEAD "):
            cur["head"] = line.split(" ", 1)[1]
        elif line.startswith("branch "):
            cur["branch"] = line.split(" ", 1)[1]
        elif line == "detached":
            cur["detached"] = True
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--out", default="",
                    help="каталог для inventory.json и inventory.md")
    args = ap.parse_args()

    dirs = sorted(d for d in os.listdir(args.root)
                  if os.path.isdir(os.path.join(args.root, d)) and not d.startswith("."))
    infos = [repo_info(os.path.join(args.root, d)) for d in dirs]
    infos = [i for i in infos if i.get("git")]
    asked = [i for i in infos if i["name"] in ASKED]
    others = [i for i in infos if i["name"] not in ASKED]

    wt = worktrees(os.path.join(args.root, "engine"))
    result = {"root": args.root, "asked": asked, "others": others, "worktrees": wt}

    md = []
    md.append("| Каталог | Репо | Ветка | HEAD | Последний коммит | Грязных файлов | Stash | Ahead/behind |")
    md.append("| --- | --- | --- | --- | --- | ---: | ---: | --- |")
    for i in asked + others:
        mark = "" if i["name"] in ASKED else " (не из задания)"
        md.append("| `%s`%s | %s | `%s` | `%s` | %s | %d | %d | %s |" % (
            i["name"], mark, i.get("top", i["path"]), i.get("branch", ""),
            (i.get("head") or "")[:8], i.get("subject", ""), i["dirty_count"],
            len(i.get("stashes") or []), i.get("ahead_behind", "")))
    md.append("")
    md.append("## Незакоммиченные файлы")
    for i in asked + others:
        if not i.get("dirty"):
            continue
        md.append("### %s" % i["name"])
        for l in i["dirty"]:
            md.append("- `%s`" % l)
        for s in i.get("stashes") or []:
            md.append("- stash: `%s`" % s)
        md.append("")
    md.append("## Worktree (из engine)")
    md.append("| Путь | HEAD | Ветка |")
    md.append("| --- | --- | --- |")
    for w in wt:
        md.append("| `%s` | `%s` | `%s` |" % (
            w.get("path", ""), (w.get("head") or "")[:8],
            w.get("branch", "(detached)")))
    text = "\n".join(md) + "\n"
    print(text)

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "git-inventory.json"), "w",
                  encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        with open(os.path.join(args.out, "git-inventory.md"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("saved: %s, %s" % (os.path.join(args.out, "git-inventory.json"),
                                 os.path.join(args.out, "git-inventory.md")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
