"""Детализация git-состояния стенда для отчёта по локальному ПК.

Что мерит:
  --trees    кто есть кто: common-dir каждого репа куста (worktree или независимый .git),
             резолвит дубликаты C:\\Projects и E:\\...\\Github
  --mine     мои коммиты (включая мержи и реверты) за окно 14.11 16:00 -> сейчас по каждому
             уникальному общему .git, плюс есть ли коммит в каком remote-логе
  --dirty    состояние рабочего дерева каждого уникального репа: ветка, отставание,
             число изменённых/untracked файлов и первые имена
  --pins     судьба конкретных хешей из планов 14.11 (мержи комплекта и реверт ноги llama)
"""

import pathlib
import re
import subprocess
import sys
from collections import defaultdict

SINCE = "2026-11-14 16:00:00"
REPOS = [
    r"C:\Projects\Strata-3060Ti\engine",
    r"C:\Projects\Strata-3060Ti\engine-kit-kitall",
    r"C:\Projects\Strata-3060Ti\engine-pr",
    r"C:\Projects\Strata-3060Ti\engine-upstream",
    r"C:\Projects\Strata-3060Ti\harness",
    r"C:\Projects\Strata-3060Ti\llama.cpp",
    r"C:\Projects\Strata-3060Ti\llama-kit",
    r"C:\Projects\Strata-3060Ti\llama-master",
    r"C:\Projects\Strata-3060Ti\llama-3cf",
    r"C:\Projects\Strata-3060Ti\llama-pr",
    r"C:\Projects\Strata-3060Ti\llama-moecache",
    r"E:\eXample\Documents\Source\Github\Strata-3060Ti\engine",
    r"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-kit",
    r"E:\eXample\Documents\Source\Github\Fork\gpu-unlock",
    r"E:\eXample\Documents\Source\Github\Qoder_i18n",
    r"E:\eXample\Documents\Source\Github\qoder-ru-agent",
    r"E:\eXample\Documents\Source\Github\Fork\github_desktop_bahooo",
]
PINS = ["493b7973f", "6732f99e0", "d9eed0832", "0680dab9", "82f30fb8", "ac346145",
        "29fc3cad", "a511692", "13fd4de", "d797be8b"]
ME = re.compile(r"(BaHooo|bahooo)", re.I)


def run(args, cwd=None):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def git(repo, args):
    return run(["git", "-C", repo] + args)


def unique_by_common():
    groups = defaultdict(list)
    for r in REPOS:
        p = pathlib.Path(r)
        if not (p / ".git").exists():
            print(f"  НЕТ РЕПОЗИТОРИЯ: {r}")
            continue
        rc, common, _ = git(r, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
        groups[common].append(r)
    return groups


def mode_trees() -> int:
    print("=== --trees: общие .git (worktree-и одного куста сворачиваются) ===")
    for common, members in unique_by_common().items():
        print(f"\n  common-dir: {common}")
        for m in members:
            rc, top, _ = git(m, ["rev-parse", "--show-toplevel"])
            rc2, br, _ = git(m, ["rev-parse", "--abbrev-ref", "HEAD"])
            print(f"     {m}   toplevel={top}   HEAD={br}")
    return 0


def mode_mine() -> int:
    print(f"=== --mine: мои коммиты с {SINCE} (по уникальным .git) ===")
    fmt = "%H\x1f%h\x1f%ad\x1f%an\x1f%s"
    for common, members in unique_by_common().items():
        rep = members[0]
        rc, out, err = git(rep, ["log", "--all", f"--since={SINCE}", "--date=iso-local",
                                 f"--pretty=format:{fmt}"])
        if rc != 0:
            print(f"  git log не удалось в {rep}: {err[:120]}")
            continue
        mine = []
        for ln in out.splitlines():
            parts = (ln.split("\x1f") + [""] * 5)[:5]
            if ME.search(parts[3]):
                mine.append(parts)
        if not mine:
            continue
        print(f"\n  --- {common}  (представитель: {rep}) ---")
        for _, short, when, who, subj in mine:
            rc2, ns, _ = git(rep, ["show", "--numstat", "--format=", short])
            files = adds = dels = 0
            for ln in ns.splitlines():
                ps = ln.split("\t")
                if len(ps) >= 3 and ps[0].isdigit() and ps[1].isdigit():
                    files += 1
                    adds += int(ps[0])
                    dels += int(ps[1])
            rc3, inremote, _ = git(rep, ["branch", "-r", "--contains", short])
            where = inremote.split("\n")[0].strip() if inremote else "ЛОКАЛЬНЫЙ (нет ни в одном remote)"
            print(f"    {short} {when} {who}: {subj[:88]}  (+{adds}/-{dels}, {files})  в remote: {where}")
        print(f"    всего моих: {len(mine)}")
    return 0


def mode_dirty() -> int:
    print("=== --dirty: рабочее дерево ===")
    for common, members in unique_by_common().items():
        for rep in members:
            rc, sb, _ = git(rep, ["status", "-sb"])
            head = sb.split("\n")[0] if sb else ""
            rc2, porz, _ = git(rep, ["status", "--porcelain"])
            lines = [l for l in porz.split("\n") if l.strip()]
            if not lines:
                print(f"  {rep}: {head}  — чисто")
                continue
            print(f"  {rep}: {head}  — объектов {len(lines)}")
            for l in lines[:12]:
                print(f"      {l}")
            if len(lines) > 12:
                print(f"      … ещё {len(lines) - 12}")
    return 0


def mode_pins() -> int:
    print("=== --pins: судьба конкретных хешей ===")
    commons = unique_by_common()
    for h in PINS:
        hits = []
        for common, members in commons.items():
            for rep in members:
                rc, out, _ = git(rep, ["log", "-1", "--date=iso-local",
                                       "--pretty=%h %ad %an: %s", h])
                if rc == 0 and out:
                    rc2, br, _ = git(rep, ["branch", "-a", "--contains", h])
                    refs = [b.strip().lstrip("* ") for b in br.split("\n") if b.strip()]
                    remotes = [b for b in refs if "/" in b]
                    local = [b for b in refs if "/" not in b]
                    hits.append((rep, out, len(local), remotes[:6]))
                    break
        if not hits:
            print(f"  {h}: ни в одном репе куста не найден")
            continue
        rep, subj, nlocal, remotes = hits[0]
        print(f"  {h}: {subj[:80]}")
        print(f"      реп: {rep}")
        print(f"      локальных веток содержит: {nlocal}; remote-tracking: {len(remotes)} {remotes}")
    return 0


def mode_cwd() -> int:
    print("=== --cwd: что за папка рабочий каталог сеанса ===")
    for path in [r"E:\eXample\Documents\Source\Github\Fork\gpu-unlock"]:
        p = pathlib.Path(path)
        g = p / ".git"
        kind = "нет"
        if g.is_symlink():
            kind = "symlink"
        elif g.is_dir():
            kind = "каталог"
        elif g.is_file():
            kind = "файл (gitfile)"
        print(f"  {path}: существует={p.exists()}  .git={kind}")
        if p.exists():
            children = sorted(x.name for x in p.iterdir())[:25]
            print(f"      содержимое: {children}")
            for arg in ("--git-dir", "--show-toplevel", "--is-inside-work-tree"):
                rc, out, err = git(path, ["rev-parse", arg])
                print(f"      rev-parse {arg}: rc={rc} {out or err}")
    return 0


def main() -> int:
    args = [a for a in sys.argv[1:] if a.startswith("--")] or ["--trees"]
    modes = {"--trees": mode_trees, "--mine": mode_mine, "--dirty": mode_dirty,
             "--pins": mode_pins, "--cwd": mode_cwd}
    for a in args:
        fn = modes.get(a)
        if fn is None:
            print(f"неизвестный режим: {a}")
            return 2
        rc = fn()
        if rc:
            return rc
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
