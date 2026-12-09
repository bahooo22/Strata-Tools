#!/usr/bin/env python -X utf8
# §4.7 после чистки: (1) что именно я пометила под удаление утром 12.11 (первичник - JSONL
# сессии), (2) потеряно ли что-то из удалённого: живы ли ветки, есть ли уникальные коммиты,
# сташи и проиндексированные, но не закоммиченные содержимые удалённых worktree.
import glob, json, os, re, subprocess, sys

CAND = [r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock"
        r"\211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl",
        r"G:\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock"
        r"\211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl"]
R = r"C:/Projects/Strata-3060Ti"
NEEDLE = re.compile(r"build-kit-cold2|build-kit-cold3|kit-all|кандидат|удалить|УДАЛИТЬ|worktree")

log = next((p for p in CAND if os.path.exists(p)), None)
print("=== 1. Что я помечала (первичник лога сессии) ===")
if not log:
    print("ЛОГ НЕ НАЙДЕН ни по одному из путей:", *CAND, sep="\n  ")
    sys.exit(2)
print(f"носитель: {log}  ({os.path.getsize(log)} Б)")
hits = 0
with open(log, encoding="utf-8", errors="replace") as fh:
    for ln, line in enumerate(fh, 1):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        msg = rec.get("message") or {}
        if msg.get("role") != "assistant":
            continue
        for c in (msg.get("content") or []):
            txt = c.get("text") if c.get("type") == "text" else ""
            if not txt or "build-kit" not in txt:
                continue
            low = txt.lower()
            if "кандидат" not in low and "удал" not in low:
                continue
            hits += 1
            print(f"\n=== пометка {hits} @ {rec.get('timestamp','?')} line {ln} "
                  f"({len(txt)} символов) ===")
            print(txt.replace("\r\n", "\n"))
print(f"\nвсего совпадений пометок: {hits}")

print("\n=== 2. Ветки удалённых worktree: живы ли и содержатся ли в main/bench ===")
branches = {
    "engine": ["fa-mma", "q4k-down-experts", "super-chunk", "all-build-2026-11-09",
               "gdn-step0", "pr-super-chunk", "upstream-patches",
               "q4k-down-experts-upstream", "pr-fa-mma", "kit-all"],
    "llama.cpp": ["h2d-hooks-head", "pr-h2d-event-lifetime", "fix-moe-cache-tune-room"],
}
for repo, brs in branches.items():
    print(f"--- {repo} ---")
    for b in brs:
        r = subprocess.run(["git", "-C", f"{R}/{repo}", "rev-parse", "--verify", f"refs/heads/{b}"],
                           capture_output=True, text=True)
        if r.returncode:
            print(f"  ветки НЕТ в refs: {b}")
            continue
        tip = r.stdout.strip()[:9]
        only = subprocess.run(["git", "-C", f"{R}/{repo}", "rev-list", "--count",
                               f"refs/heads/{b}", "--not", "--remotes"],
                              capture_output=True, text=True).stdout.strip()
        inmain = subprocess.run(["git", "-C", f"{R}/{repo}", "merge-base", "--is-ancestor",
                                 f"refs/heads/{b}", "main"], capture_output=True).returncode == 0
        reach = subprocess.run(["git", "-C", f"{R}/{repo}", "merge-base", "--is-ancestor",
                                f"refs/heads/{b}", "HEAD"], capture_output=True)
        print(f"  {b:28} tip {tip}  коммитов вне origin/*: {only:>5}  в main: "
              f"{'да' if inmain else 'НЕТ'}  предок HEAD: {'да' if reach.returncode == 0 else 'НЕТ'}")
    for stash in subprocess.run(["git", "-C", f"{R}/{repo}", "stash", "list"],
                                capture_output=True, text=True).stdout.splitlines():
        print(f"  STASH: {stash}")

print("\n=== 3. Индексы удалённых worktree: есть ли в них незакоммиченное ===")
for repo in ["engine", "llama.cpp"]:
    for wd in sorted(glob.glob(f"{R}/{repo}/.git/worktrees/*")):
        name = os.path.basename(wd)
        gp = os.path.join(wd, "gitdir")
        path = open(gp, encoding="utf-8").read().strip() if os.path.exists(gp) else "?"
        if os.path.exists(path):
            continue
        idx = os.path.join(wd, "index")
        n = "?"
        if os.path.exists(idx):
            env = dict(os.environ, GIT_DIR=wd)
            r = subprocess.run(["git", "diff", "--cached", "--name-only", "HEAD"], env=env,
                               capture_output=True, text=True)
            n = len([x for x in r.stdout.splitlines() if x]) if r.returncode == 0 else f"rc={r.returncode}"
        untracked_note = " (untracked проверить нечем: дерева нет)"
        print(f"  {repo}/{name}: каталога нет ({path}), индекс есть: {os.path.exists(idx)}, "
              f"закоммиченных из индекса, но не в HEAD: {n}{untracked_note}")
