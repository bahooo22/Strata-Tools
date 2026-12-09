import subprocess

REPOS = {
    "Strata": "https://github.com/bahooo22/Strata",
    "llama": "https://github.com/bahooo22/llama.cpp",
}
REFS = {"Strata": ["main"], "llama": ["kit-all-sync", "master", "fork/master"]}

for who, url in REPOS.items():
    for ref in REFS[who]:
        p = subprocess.run(["git", "ls-remote", url, f"refs/heads/{ref}"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
        lines = [l for l in (p.stdout or "").splitlines() if l.strip()]
        tip = lines[0].split()[0][:12] if lines else "НЕТ"
        print(f"{who} refs/heads/{ref}: rc={p.returncode} совпадений={len(lines)} tip={tip} "
              f"err={(p.stderr or '').strip()[:80]}")
