#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

import psutil

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/preflight")
PLUGIN = pathlib.Path(r"C:/Users/eXample/.qoder/plugins/cache/local/strata-merge-policy/0.1.1/skills/merge-with-evidence/scripts")
OLD_UPSTREAM = "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6"
NEW_UPSTREAM = "2af30ccaa0729177c4725ee2073f72bf550e2f86"


def run(name: str, argv: list[str], timeout: int = 600) -> dict[str, object]:
    started = time.time()
    result = subprocess.run(argv, cwd=REPO, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=timeout)
    text = result.stdout + result.stderr
    path = OUT / f"{name}.log"
    path.write_text(text, encoding="utf-8", errors="replace")
    return {"name": name, "argv": argv, "rc": result.returncode, "seconds": round(time.time() - started, 2), "log": str(path)}


def barrier() -> dict[str, object]:
    deadline = time.time() + 300
    busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    while busy and time.time() < deadline:
        time.sleep(3)
        busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    if busy:
        raise RuntimeError("strata-процесс не завершился за 300 s; чужой прогон не прерываю")
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, encoding="utf-8")
    used = int(re.search(r"\d+", out).group())
    free = psutil.virtual_memory().available / (1 << 30)
    deadline = time.time() + 300
    while (used >= 50 or free < 20) and time.time() < deadline:
        time.sleep(3)
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, encoding="utf-8")
        used = int(re.search(r"\d+", out).group())
        free = psutil.virtual_memory().available / (1 << 30)
    return {"vramUsedMiB": used, "ramAvailableGiB": round(free, 2), "ok": used < 50 and free >= 20}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    checks = [
        run("git-status", ["git", "status", "--short", "--branch"]),
        run("git-refs", ["git", "rev-parse", "HEAD", "upstream/main"]),
        run("git-merge-base", ["git", "merge-base", "HEAD", "upstream/main"]),
        run("git-ahead-behind", ["git", "rev-list", "--left-right", "--count", "HEAD...upstream/main"]),
        run("git-remote", ["git", "ls-remote", "--heads", "upstream", "main"]),
        run("git-upstream-commits", ["git", "log", "--oneline", f"{OLD_UPSTREAM}..{NEW_UPSTREAM}"]),
        run("git-upstream-stat", ["git", "diff", "--stat", f"{OLD_UPSTREAM}..{NEW_UPSTREAM}"]),
        run("tool-preflight", [str(PYTHON), "-X", "utf8", "tools/upstream_merge/upstream_merge.py", "preflight", "--repo", str(REPO), "--ours", "HEAD", "--upstream", "upstream/main", "--format", "json"]),
        run("unit", [str(PYTHON), "-X", "utf8", "-m", "unittest", "tools.upstream_merge.test_upstream_merge", "-v"]),
        run("selftest", [str(PYTHON), "-X", "utf8", "tools/upstream_merge/upstream_merge.py", "selftest"]),
        run("plugin-selftest", [str(PYTHON), "-X", "utf8", str(PLUGIN / "merge-gate.py"), "selftest"]),
        run("plugin-edge", [str(PYTHON), "-X", "utf8", str(PLUGIN / "test-merge-gate-edge-cases.py")]),
    ]
    resource = barrier()
    refs = (OUT / "git-refs.log").read_text(encoding="utf-8").splitlines()
    remote = (OUT / "git-remote.log").read_text(encoding="utf-8").splitlines()
    summary = {
        "date": "2026-11-25",
        "ours": refs[0] if refs else None,
        "upstream": refs[1] if len(refs) > 1 else None,
        "remoteMain": remote[0].split()[0] if remote and remote[0].split() else None,
        "expectedUpstream": NEW_UPSTREAM,
        "resources": resource,
        "checks": checks,
        "ok": all(item["rc"] == 0 for item in checks) and resource["ok"] and bool(refs) and refs[-1] == NEW_UPSTREAM,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Upstream 2af30cca preflight", "", f"- verdict: {'PASS' if summary['ok'] else 'FAIL'}", f"- ours: {summary['ours']}", f"- upstream: {summary['upstream']}", f"- remote: {summary['remoteMain']}", f"- barrier: VRAM {resource['vramUsedMiB']} MiB, RAM {resource['ramAvailableGiB']} GiB", "", "| Check | rc | seconds | log |", "|---|---:|---:|---|"]
    for item in checks:
        lines.append(f"| {item['name']} | {item['rc']} | {item['seconds']} | {item['log']} |")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": summary["ok"], "checks": len(checks), "resources": resource, "summary": str(OUT / 'summary.json')}, ensure_ascii=False))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
