# Съём GitHub compare bahooo22/Strata:main ... Niko1221:Strata:main в хранилище glm.
# Только чтение: API + патчи коммитов. Токен берётся из git credential fill и никогда не печатается.
# Запуск: python fetch_compare_niko1221_2026_11_23.py [--outdir DIR] [--max-patches N] [--selftest]
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

BASE_REPO = "bahooo22/Strata"
BASE_BRANCH = "main"
HEAD_REPO = "Niko1221/Strata"
HEAD_BRANCH = "main"
UA = "BaHooo-research/1.0 (read-only compare survey)"


def token():
    try:
        p = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True, text=True, timeout=15,
        )
        for line in (p.stdout or "").splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")


def get(url, tok, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + tok if tok else {},
        "User-Agent": UA,
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if not tok:
        req.remove_header("Authorization")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-23_session\niko1221-diff")
    ap.add_argument("--max-patches", type=int, default=60)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        for name, want in (("url build", "https://api.github.com/repos/%s/compare/%s...%s:%s:%s" % (
                BASE_REPO, BASE_BRANCH, HEAD_REPO.split("/")[0], HEAD_REPO, HEAD_BRANCH)),):
            ok = name and want.startswith("https://api.github.com/") and "Niko1221" in want
            print("selftest %-14s %s" % (name, "ok" if ok else "FAIL"))
        return 0 if ok else 1

    tok = token()
    print("auth token present: %s" % ("yes" if tok else "no"))
    os.makedirs(args.outdir, exist_ok=True)
    pdir = os.path.join(args.outdir, "patches")
    os.makedirs(pdir, exist_ok=True)

    url = "https://api.github.com/repos/%s/compare/%s...%s:%s:%s?per_page=300" % (
        BASE_REPO, BASE_BRANCH, HEAD_REPO.split("/")[0], HEAD_REPO, HEAD_BRANCH)
    raw = get(url, tok)
    data = json.loads(raw)
    with open(os.path.join(args.outdir, "compare.json"), "wb") as f:
        f.write(raw)

    commits = data.get("commits", []) or []
    files = data.get("files", []) or []
    status = data.get("status", "?")
    total = data.get("total_commits", "?")
    print("status=%s total_commits=%s commits_listed=%d files_listed=%d truncated_flag=%s" % (
        status, total, len(commits), len(files), data.get("diff_truncated_at", "")))
    print("ahead_by=%s behind_by=%s merge_base=%s" % (
        data.get("ahead_by"), data.get("behind_by"), (data.get("merge_base_commit") or {}).get("sha")))

    with open(os.path.join(args.outdir, "files.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("status\tadditions\tdeletions\tpath\n")
        for x in files:
            f.write("%s\t%s\t%s\t%s\n" % (x.get("status"), x.get("additions"), x.get("deletions"), x.get("filename")))

    with open(os.path.join(args.outdir, "commits.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("sha\tauthor\tdate\tsubject\n")
        for c in commits:
            cm = c.get("commit", {})
            f.write("%s\t%s\t%s\t%s\n" % (
                c.get("sha"),
                (cm.get("author") or {}).get("name"),
                (cm.get("author") or {}).get("date"),
                (cm.get("message") or "").splitlines()[0] if cm.get("message") else ""))

    missing = 0
    for i, c in enumerate(commits):
        if i >= args.max_patches:
            print("patch cap reached at %d of %d commits" % (args.max_patches, len(commits)))
            break
        sha = c.get("sha")
        out = os.path.join(pdir, "%s.patch" % sha[:10])
        if os.path.exists(out):
            continue
        got = None
        for repo in (HEAD_REPO, BASE_REPO):
            try:
                got = get("https://api.github.com/repos/%s/commits/%s" % (repo, sha), tok,
                          accept="application/vnd.github.diff")
                break
            except urllib.error.HTTPError as e:
                missing += 1
                print("patch %s %s -> HTTP %s" % (repo, sha[:10], e.code))
            except Exception as e:
                missing += 1
                print("patch %s %s -> %s" % (repo, sha[:10], type(e).__name__))
        if got:
            with open(out, "wb") as f:
                f.write(got)

    print("patches=%d (http failures seen: %d) in %s" % (len(os.listdir(pdir)), missing, pdir))
    print("outdir=%s" % args.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
