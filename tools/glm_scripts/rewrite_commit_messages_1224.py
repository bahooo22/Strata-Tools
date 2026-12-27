#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild the commit chain 5aa8bf370..d880d3df7 with two corrected messages (amend without checkout).

For every commit in CHAIN a new object is made with git commit-tree: same tree, same author/committer
(name, email, dates), parent = previous rebuilt commit (or the original parent for the first one).
Messages of the commits listed in FIX come from the given files; the others are the raw original bodies.
Prints "old new subject" lines and a verification of tree/body equality.
"""
import os
import re
import subprocess
import sys
import tempfile

REPO = r"C:/Projects/Strata-3060Ti/engine"
CHAIN = ["5aa8bf370", "13ccc9ecc", "58cb374ea", "d55069672", "f703399a4", "6ed8a6f6d", "b2d534017", "b9d54de85",
         "d880d3df7"]
FIX = {
    "5aa8bf370": os.path.join(REPO, ".git/MSG_5aa-fix.txt"),
    "f703399a4": os.path.join(REPO, ".git/MSG_f703-fix.txt"),
}


def git(*args, env=None, text=False):
    r = subprocess.run(["git", "-C", REPO, *args], capture_output=True, env=env)
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
    return r.stdout.decode("utf-8") if text else r.stdout


def parse_id(line, what):
    m = re.match(r"%s (.*) <(.*)> (\d+) ([+-]\d+)$" % what, line)
    if not m:
        raise SystemExit("bad %s line: %r" % (what, line))
    return m.group(1), m.group(2), m.group(3), m.group(4)


def main():
    full = {h: git("rev-parse", h, text=True).strip() for h in CHAIN}
    new = {}
    for i, h in enumerate(CHAIN):
        f = full[h]
        raw = git("cat-file", "commit", f)
        idx = raw.index(b"\n\n")
        hdr = raw[:idx].decode("utf-8")
        body = raw[idx + 2:]
        lines = hdr.split("\n")
        tree = [l for l in lines if l.startswith("tree ")][0][5:]
        author = [l for l in lines if l.startswith("author ")][0]
        committer = [l for l in lines if l.startswith("committer ")][0]
        an, ae, at, atz = parse_id(author, "author")
        cn, ce, ct, ctz = parse_id(committer, "committer")
        env = os.environ.copy()
        env.update(GIT_AUTHOR_NAME=an, GIT_AUTHOR_EMAIL=ae, GIT_AUTHOR_DATE="%s %s" % (at, atz),
                   GIT_COMMITTER_NAME=cn, GIT_COMMITTER_EMAIL=ce, GIT_COMMITTER_DATE="%s %s" % (ct, ctz))
        if i == 0:
            parent = git("rev-parse", f + "^", text=True).strip()
        else:
            parent = new[CHAIN[i - 1]]
        if h in FIX:
            msgfile = FIX[h]
            with open(msgfile, "r", encoding="utf-8", newline="") as fh:
                want_body = fh.read().rstrip("\n").encode("utf-8") + b"\n"
        else:
            with tempfile.NamedTemporaryFile(delete=False) as tf:
                tf.write(body)
                msgfile = tf.name
            want_body = body
        out = git("commit-tree", tree, "-p", parent, "-F", msgfile, env=env, text=True).strip()
        new[h] = out
        # verify body and tree of the new object
        raw2 = git("cat-file", "commit", out)
        idx2 = raw2.index(b"\n\n")
        body2 = raw2[idx2 + 2:]
        tree2 = [l for l in raw2[:idx2].decode("utf-8").split("\n") if l.startswith("tree ")][0][5:]
        ok = (tree2 == tree) and (body2 == want_body)
        subj = want_body.split(b"\n")[0].decode("utf-8", "replace")
        print("%s %s tree_ok=%s body_ok=%s %s" % (h, out[:9], tree2 == tree, body2 == want_body, subj[:60]))
        if not ok:
            print("  MISMATCH: tree %s/%s body_len %d/%d" % (tree2, tree, len(body2), len(want_body)))
            if body2 != want_body:
                print("  body2:", repr(body2[-80:]))
                print("  want :", repr(want_body[-80:]))
            raise SystemExit(1)
    print("NEW_TIP", new[CHAIN[-1]])
    print("NEW_BASE58", new["58cb374ea"])


if __name__ == "__main__":
    main()
