"""Носитель diff против дерева коммита: применяемость, дерево, LF-норма по файлам.

Зачем: в треках docs/H носители PATCH режутся из рабочего дерева с autocrlf, и слот реестра
оказывается CRLF-дифом, который не ложится на свою базу. Мера отвечает на три вопроса отдельно:
проходит ли apply без флагов, совпадает ли дерево после применения, и чем именно отличаются файлы.

Боевой индекс не трогается: вся работа идёт на отдельном GIT_INDEX_FILE, файл индекса удаляется.

Пример:
  python -X utf8 patch_carrier_vs_commit.py --repo C:/Projects/Strata-3060Ti/docs \
      --carrier PATCH-r32-sidecar.diff --base 42650fd --commit 0932fd8
"""
import argparse
import hashlib
import os
import subprocess
import sys


def sh(repo, args, env=None, inp=None):
    p = subprocess.run(["git", "-C", repo] + args, env=env, input=inp,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--carrier", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--commit", required=True)
    args = ap.parse_args()

    data = open(args.carrier, "rb").read()
    print("носитель: %s | байт %d | sha256[:12] %s | CR %d | строк %d" % (
        os.path.basename(args.carrier), len(data), hashlib.sha256(data).hexdigest()[:12],
        data.count(b"\r"), len(data.decode("utf-8", "replace").splitlines())))

    rc, stat = sh(args.repo, ["apply", "--stat", "--ignore-whitespace", args.carrier])
    files = [l.split("|")[0].strip() for l in stat.splitlines() if "|" in l]
    print("покрытие носителя rc=%d | файлов %d: %s" % (rc, len(files), ", ".join(files)))

    rc, namestat = sh(args.repo, ["diff", "--name-only", args.base, args.commit])
    want_files = [x for x in namestat.splitlines() if x]
    print("файлов в коммите: %d | вне носителя: %s" % (
        len(want_files), [f for f in want_files if f not in files] or "нет"))

    idx = os.path.join(os.environ.get("TEMP", "/tmp"), "carrier_check_index")
    if os.path.exists(idx):
        os.remove(idx)
    env = dict(os.environ)
    env["GIT_INDEX_FILE"] = idx
    try:
        sh(args.repo, ["read-tree", args.base], env)
        rc_hard, _ = sh(args.repo, ["apply", "--cached", "--check"], env, data)
        rc_iw, _ = sh(args.repo, ["apply", "--cached", "--ignore-whitespace"], env, data)
        print("git apply --cached --check rc=%d | с --ignore-whitespace rc=%d" % (rc_hard, rc_iw))
        if rc_iw:
            return 1
        _, tree = sh(args.repo, ["write-tree"], env)
        _, commit_tree = sh(args.repo, ["rev-parse", args.commit + "^{tree}"])
        print("дерево носителя %s | дерево канала %s | %s" % (
            tree[:12], commit_tree[:12], "СОВПАЛИ" if tree == commit_tree else "РАСХОЖДЕНИЕ"))
        if tree == commit_tree:
            return 0
        _, diff = sh(args.repo, ["diff", "--cached", "--name-only", args.commit], env)
        for name in [x for x in diff.splitlines() if x]:
            a = subprocess.run(["git", "-C", args.repo, "cat-file", "blob", commit_tree + ":" + name],
                               stdout=subprocess.PIPE).stdout
            b = subprocess.run(["git", "-C", args.repo, "cat-file", "blob", tree + ":" + name],
                               stdout=subprocess.PIPE).stdout
            print("   %-40s канал %8d | носитель %8d | равны после LF-нормы: %s" % (
                name, len(a), len(b), a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")))
        return 2
    finally:
        if os.path.exists(idx):
            os.remove(idx)


if __name__ == "__main__":
    sys.exit(main())
