"""Rewrite every RU: commit body in the fork to the reference format, preserving upstream objects.

A commit is re-objected ONLY if it is an RU commit or a descendant of one AND is not reachable from
upstream/main: upstream commits keep their hashes, so the merge-base with upstream stays 7db50583b.
Already-reference bilingual bodies (--- + EN mirror) are kept byte-for-byte; only their parents change.

Range: parent-of-oldest-RU .. HEAD, topo order (parents first).  Gates check_body + leakcheck run per RU
commit; check_body cannot parse binary rows (-/-), so a mismatch whose every path is binary is counted as
BINARY-EXC, not as a failure.

    python rewrite_all_fork_msgs_keep_upstream_2026-12-11.py --dry
    python rewrite_all_fork_msgs_keep_upstream_2026-12-11.py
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
UPSTREAM = "7db50583b"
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


def is_formatted(msg: str) -> bool:
    return "\n---\n" in msg and re.search(r"^EN: ", msg, re.M) is not None


def quote(lines) -> list:
    return ["> " + l if l.strip() else ">" for l in lines]


def new_message(sha: str, parent: str, old_msg: str, bare: str) -> str:
    # Quoted with "> " so historical per-file bullets are not parsed by check_body.
    lines = old_msg.splitlines()
    parts = old_msg.split("\n---\n", 1)
    if len(parts) == 2:
        ru_orig = parts[0].splitlines()[1:]
        en_orig = parts[1].splitlines()[1:]
    else:
        ru_orig = en_orig = lines[1:]
    rows = numstat(sha, parent)
    ru = [f"RU: {bare}", "",
          "Ретро-оформление коммита форка по эталону (двуязычное тело); дерево и код не изменены."]
    en = [f"EN: {bare}", "",
          "Retro-formatting of a fork commit to the reference (bilingual body); the tree and code are unchanged."]
    if any(l.strip() for l in ru_orig):
        ru += ["", "Исходное сообщение:"] + quote(ru_orig)
    if any(l.strip() for l in en_orig):
        en += ["", "Original message:"] + quote(en_orig)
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


def gate(msg_path: Path, new: str, binary: set) -> list:
    """Return fatal problem lines; binary-only mismatches and structurally empty diffs are excused."""
    chk = subprocess.run([sys.executable, "-X", "utf8", SKILL, str(msg_path), "--head", new],
                         capture_output=True, text=True, encoding="utf-8")
    if chk.returncode == 0:
        return []
    if "CHECK FAILED: empty input" in chk.stdout:
        print(f"  EMPTY-EXC {new[:9]}", flush=True)
        return []
    fatal = []
    excused = 0
    for line in chk.stdout.splitlines():
        if line.startswith("NUMSTAT PATH NOT IN BODY: "):
            p = line[len("NUMSTAT PATH NOT IN BODY: "):].split(" (+")[0]
            if p in binary:
                excused += 1
                continue
        if line.startswith(("lines_checked=", "BODY MISMATCH:")):
            continue
        fatal.append(line)
    if excused:
        print(f"  BINARY-EXC {new[:9]} paths={excused}", flush=True)
    return fatal


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-gates", action="store_true")
    a = ap.parse_args()

    oldest = g(["log", "--grep=^RU:", "--reverse", "--topo-order", "--format=%H"]).stdout.split()[0]
    base = g(["rev-parse", oldest + "^"]).stdout.strip()
    head = g(["rev-parse", "HEAD"]).stdout.strip()
    shas = g(["rev-list", "--reverse", "--topo-order", f"{base}..{head}"]).stdout.split()
    if a.limit:
        shas = shas[: a.limit]
    up_anc = set(g(["rev-list", UPSTREAM]).stdout.split())
    print(f"base {base[:9]} head {head[:9]} commits {len(shas)} upstream {UPSTREAM}", flush=True)

    batch = subprocess.Popen(GIT + ["cat-file", "--batch"], cwd=REPO, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    meta = {}
    for sha in shas:
        batch.stdin.write((sha + "\n").encode())
        batch.stdin.flush()
        header = batch.stdout.readline().decode("utf-8", "replace").split()
        raw = batch.stdout.read(int(header[2]))
        batch.stdout.read(1)
        head_part, _, msg = raw.partition(b"\n\n")
        meta[sha] = {"head": head_part.decode("utf-8", "replace").splitlines(),
                     "msg": msg.decode("utf-8", "replace")}
    batch.stdin.close()
    batch.wait()

    mapping = {}
    rewritten = 0
    kept = 0
    ru_done = 0
    ru_total = 0
    leak_bad = 0
    check_bad = 0
    for sha in shas:
        m = meta[sha]
        lines = m["head"]
        tree = next(l[5:] for l in lines if l.startswith("tree "))
        parents = [l[7:] for l in lines if l.startswith("parent ")]
        msg = m["msg"]
        subject = msg.splitlines()[0].strip() if msg.strip() else ""
        ru_line = re.search(r"^RU: (.+)$", msg, re.M)
        is_ru = subject.startswith("RU:") or ru_line is not None
        if is_ru:
            ru_total += 1
        if sha in up_anc:
            mapping[sha] = sha
            kept += 1
            continue
        touched = is_ru or any(mapping.get(p, p) != p for p in parents)
        if not touched:
            mapping[sha] = sha
            kept += 1
            continue
        if is_ru:
            bare = subject[3:].strip() if subject.startswith("RU:") else ru_line.group(1).strip()
            newmsg = new_message(sha, parents[0] if parents else base, msg, bare)
        else:
            newmsg = msg
        msg_path = REPO / ".git" / f"MSG_hist_{sha[:9]}"
        msg_path.write_text(newmsg, encoding="utf-8", newline="\n")
        args = ["commit-tree", tree]
        for p in parents:
            args += ["-p", mapping.get(p, p)]
        args += ["-F", str(msg_path)]

        def who(prefix):
            line = next(l for l in lines if l.startswith(prefix + " "))
            mo = re.match(r".* <(.*)> (\d+) ([+-]\d{4})$", line)
            return line[len(prefix) + 1:line.rindex(" <")], mo.group(1), mo.group(2) + " " + mo.group(3)
        an, ae, ad = who("author")
        cn, ce, cd = who("committer")
        env = dict(os.environ, GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE=ad,
                   GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE=cd)
        r = subprocess.run(GIT + args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", env=env)
        new = r.stdout.strip()
        if not new:
            print("commit-tree failed at", sha, r.stderr[:300])
            return 2
        mapping[sha] = new
        rewritten += 1
        if is_ru:
            ru_done += 1
            if not a.no_gates:
                leak = subprocess.run([sys.executable, "-X", "utf8", LEAK, "--prose", str(msg_path)],
                                      capture_output=True, text=True, encoding="utf-8")
                if leak.returncode != 0:
                    leak_bad += 1
                rows = numstat(sha, parents[0] if parents else base)
                binary = {p for p, ad, dl in rows if ad == "-" or dl == "-"}
                fatal = gate(msg_path, new, binary)
                if fatal:
                    check_bad += 1
                    print("CHECK BAD", sha[:9], fatal[-3:])
            ART.mkdir(parents=True, exist_ok=True)
            (ART / f"msg-{new[:9]}.txt").write_text(newmsg, encoding="utf-8")
        msg_path.unlink()
        if rewritten % 50 == 0:
            print(f"  rewritten {rewritten} (ru {ru_done}/{ru_total}), last {sha[:9]} -> {new[:9]}", flush=True)

    new_head = mapping[head]
    mb = g(["merge-base", new_head, UPSTREAM]).stdout.strip()
    print(f"RU reformatted: {ru_done}/{ru_total}; rewritten={rewritten}; kept={kept}; "
          f"check_bad={check_bad}; leak_bad={leak_bad}; merge-base(new,upstream)={mb[:9]}", flush=True)
    if a.dry:
        print("DRY: new tip object", new_head[:9], "refs unchanged")
        return 0
    if mb[:9] != UPSTREAM:
        print("ABORT: upstream merge-base lost")
        return 3
    if check_bad or leak_bad:
        print("ABORT: gates failed")
        return 4
    cur_main = g(["rev-parse", "refs/heads/main"]).stdout.strip()
    if g(["rev-parse", "--verify", "-q", "refs/backup/main-before-all-msgs"]).returncode != 0:
        g(["update-ref", "refs/backup/main-before-all-msgs", head])
    g(["update-ref", "refs/heads/main", new_head, cur_main])
    d = g(["diff", "--stat", head, new_head])
    print("tree diff old->new:", repr(d.stdout.strip()), "new tip", new_head[:9])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
