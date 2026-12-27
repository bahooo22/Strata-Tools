"""Rewrite every RU: commit body in the fork's history to the reference format (RU + --- + full EN mirror).

Range: base..HEAD where base is the parent of the oldest RU: commit (its 6122 commits are re-objected, all
parents remapped; non-RU messages stay byte-identical).  For a RU commit the new body keeps the original
subject and text (as the "original message"), adds the per-file (+N/-M) bullets from git diff --numstat
(first parent), the reference sections, and the EN mirror; check_body and leakcheck run per RU commit.

    python rewrite_all_fork_msgs_2026-12-11.py --dry --limit 20     # objects only, no ref move
    python rewrite_all_fork_msgs_2026-12-11.py                      # full: moves refs/heads/main
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path("C:/Projects/Strata-3060Ti/engine")
SKILL = "C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py"
LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
ART = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/msg-history")
GIT = ["git", "-C", str(REPO)]


def g(args, **kw):
    return subprocess.run(GIT + args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", **kw)


def desc(path: str):
    base = path.rsplit("/", 1)[-1]
    if path.startswith("docs/"):
        return f"документация: {base}", f"docs: {base}"
    if path.startswith(("engine/", "src/", "include/")):
        return f"код движка: {base}", f"engine code: {base}"
    if path.startswith("terminal/"):
        return f"сервер/инструменты: {base}", f"server/tools: {base}"
    if path.startswith((".github/", "tests/")):
        return f"CI/тесты: {base}", f"CI/tests: {base}"
    return f"файл: {base}", f"file: {base}"


def numstat(sha: str, parent: str):
    out = g(["diff", "--numstat", parent, sha]).stdout
    rows = []
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[2]:
            rows.append((p[2], p[0], p[1]))
    return rows


def new_message(sha: str, parent: str, old_msg: str) -> str:
    subject = old_msg.splitlines()[0].strip()
    body = "\n".join(old_msg.splitlines()[1:]).strip()
    bare = subject[3:].strip() if subject.startswith("RU:") else subject
    rows = numstat(sha, parent)
    ru = [f"RU: {bare}", "",
          "Ретро-оформление коммита форка по эталону (двуязычное тело); дерево и код не изменены."]
    en = [f"EN: {bare}", "",
          "Retro-formatting of a fork commit to the reference (bilingual body); the tree and code are unchanged."]
    if body:
        ru += ["", "Исходное сообщение:", body]
        en += ["", "Original message:", body]
    ru += ["", "Что изменено?"]
    en += ["", "What changed?"]
    for path, a, d in rows:
        dru, den = desc(path)
        ru.append(f"- `{path}` (+{a}/-{d}): {dru}")
        en.append(f"- `{path}` (+{a}/-{d}): {den}")
    if not rows:
        ru.append("- (пусто: слияние/пустой дифф относительно первого родителя)")
        en.append("- (empty: a merge/empty diff against the first parent)")
    ru += ["", "Зачем?",
           "Изменение форка из истории; суть — в заголовке и исходном сообщении выше.", "",
           "Замеры?",
           "При ретро-оформлении не переснимались; цифры — в исходной сессии и истории.", "",
           "Принятый остаток?",
           "Тело приведено задним числом; дерево коммита байт-в-байт прежнее.", "",
           "Итог", bare]
    en += ["", "Why?",
           "A fork change from history; the subject and the original message above state the intent.", "",
           "Verified",
           "Not re-run during the retro-formatting; see the original session and history.", "",
           "Accepted remainder",
           "The body was rewritten after the fact; the commit tree is byte-identical.", "",
           "Result", bare]
    return "\n".join(ru) + "\n\n---\n\n" + "\n".join(en) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-gates", action="store_true")
    a = ap.parse_args()

    oldest = g(["log", "--grep=^RU:", "--reverse", "--format=%H"]).stdout.split()[0]
    base = g(["rev-parse", oldest + "^"]).stdout.strip()
    head = g(["rev-parse", "HEAD"]).stdout.strip()
    shas = g(["rev-list", "--reverse", "--topo-order", f"{base}..{head}"]).stdout.split()
    if a.limit:
        shas = shas[: a.limit]
    print(f"base {base[:9]} head {head[:9]} commits {len(shas)}")

    batch = subprocess.Popen(GIT + ["cat-file", "--batch"], cwd=REPO, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    meta = {}
    for sha in shas:
        batch.stdin.write((sha + "\n").encode())
        batch.stdin.flush()
        header = batch.stdout.readline().decode("utf-8", "replace").split()
        raw = batch.stdout.read(int(header[2]))
        batch.stdout.read(1)  # trailing newline
        head_part, _, msg = raw.partition(b"\n\n")
        lines = head_part.decode("utf-8", "replace").splitlines()
        meta[sha] = {"raw": raw, "head": lines, "msg": msg.decode("utf-8", "replace")}
    batch.stdin.close()
    batch.wait()

    mapping = {}
    ru_done = 0
    leak_bad = 0
    check_bad = 0
    for sha in shas:
        m = meta[sha]
        tree = next(l[5:] for l in m["head"] if l.startswith("tree "))
        parents = [l[7:] for l in m["head"] if l.startswith("parent ")]
        def who(prefix):
            line = next(l for l in m["head"] if l.startswith(prefix + " "))
            mo = re.match(r".* <(.*)> (\d+) ([+-]\d{4})$", line)
            return line[len(prefix) + 1:line.rindex(" <")], mo.group(1), mo.group(2) + " " + mo.group(3)
        an, ae, ad = who("author")
        cn, ce, cd = who("committer")
        subject = m["msg"].splitlines()[0].strip() if m["msg"].strip() else ""
        is_ru = subject.startswith("RU:")
        if is_ru:
            parent = parents[0] if parents else base
            newmsg = new_message(sha, parent, m["msg"])
        else:
            newmsg = m["msg"]
        msg_path = REPO / ".git" / f"MSG_hist_{sha[:9]}"
        msg_path.write_text(newmsg, encoding="utf-8", newline="\n")
        args = ["commit-tree", tree]
        for p in parents:
            args += ["-p", mapping.get(p, p)]
        args += ["-F", str(msg_path)]
        env = dict(os.environ, GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE=ad,
                   GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE=cd)
        r = subprocess.run(GIT + args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", env=env)
        new = r.stdout.strip()
        if not new:
            print("commit-tree failed at", sha, r.stderr[:300])
            return 2
        mapping[sha] = new
        if is_ru:
            ru_done += 1
            if not a.no_gates:
                leak = subprocess.run([sys.executable, "-X", "utf8", LEAK, "--prose", str(msg_path)],
                                      capture_output=True, text=True, encoding="utf-8")
                chk = subprocess.run([sys.executable, "-X", "utf8", SKILL, str(msg_path), "--head", new],
                                     capture_output=True, text=True, encoding="utf-8")
                if leak.returncode != 0:
                    leak_bad += 1
                if chk.returncode != 0:
                    check_bad += 1
                    print("CHECK BAD", sha[:9], chk.stdout.splitlines()[-3:])
            ART.mkdir(parents=True, exist_ok=True)
            (ART / f"msg-{new[:9]}.txt").write_text(newmsg, encoding="utf-8")
        msg_path.unlink()
        if ru_done % 25 == 0 and is_ru:
            print(f"  ru done {ru_done}, last {sha[:9]} -> {new[:9]}", flush=True)

    new_head = mapping.get(head, mapping[shas[-1]])
    print(f"RU commits reformatted: {ru_done}; check_bad={check_bad}; leak_bad={leak_bad}")
    if a.dry:
        print("DRY: new tip object", new_head[:9], "refs unchanged")
        return 0
    g(["update-ref", "refs/backup/main-before-all-msgs", head])
    g(["update-ref", "refs/heads/main", new_head, head])
    d = g(["diff", "--stat", head, new_head])
    print("tree diff old->new:", repr(d.stdout.strip()), "new tip", new_head[:9])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
