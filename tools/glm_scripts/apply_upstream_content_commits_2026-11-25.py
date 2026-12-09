#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
PATCHES = OUT / "candidate-patches"
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
OURS = "996eb9195b1790f954dd48f50be27893cae93937"
UPSTREAM_BASE = "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6"
UPSTREAM = "2af30ccaa0729177c4725ee2073f72bf550e2f86"
GROUPS = [
    {
        "id": "C1",
        "subject": "Upstream: обновить версии Control/Terminal и packaging",
        "what": "Взят upstream version bump Control 0.1.68 / Terminal 0.2.21.1 и связанные release/packaging metadata; app и engine package версии не меняются.",
        "why": "Подготовить fork candidate к Control-only hotfix upstream `2af30cca`, сохранив наши expert build options и fork packaging notes.",
        "files": ["docs/AI_REFERENCE.md", "docs/CAPABILITIES.md", "docs/data/release.json", "engine/CMakeLists.txt", "terminal/strata_cli/__init__.py", "tools/packaging/README.md", "tools/packaging/UPDATES.md", "tools/release_manifest.py"],
        "setup": None,
    },
    {
        "id": "C2",
        "subject": "Upstream: создать install folder перед первым config",
        "what": "В `write_config`, `write_run_script` и Terminal install flow добавлено создание install folder до первой записи config/run script.",
        "why": "Исправить upstream #7012: первый запуск Terminal-only install больше не падает из-за отсутствующего install directory.",
        "files": ["terminal/setup.py", "terminal/strata_cli/cli.py"],
        "setup": OUT / "patches/C2-setup.patch",
    },
    {
        "id": "C3",
        "subject": "Upstream: добавить HIP RAM slack для expert plan",
        "what": "Для HIP card+RAM плана без SSD добавлен bounded RAM slack `max(0.75 GiB, 5% экспертов)` с ограничением свободной RAM; call site передаёт `ram_free_gib/backend`.",
        "why": "Убрать upstream regression, при котором точный cap план переполнялся и Experts уходили в SSD, замедляя prefill/decode.",
        "files": ["terminal/setup.py"],
        "setup": OUT / "patches/C3-setup.patch",
    },
    {
        "id": "C4",
        "subject": "Upstream: планировать HIP K/V window и выбранный тип",
        "what": "Для HIP добавлены `HIP_KV_WINDOW_TOKENS=32768`, `inkling_plan_kv` и передача выбранного fp8/fp16 типа в planner; setup call sites обновлены.",
        "why": "Исправить upstream #7022: HIP план учитывает 32K K/V window и явно выбранный K/V тип, не меняя CUDA/SYCL/Metal.",
        "files": ["terminal/setup.py", "terminal/strata_control/inkling_fit.py"],
        "setup": OUT / "patches/C4-setup.patch",
    },
    {
        "id": "C5",
        "subject": "Upstream: добавить regression tests для setup/HIP/release",
        "what": "Приняты upstream tests для install folder, HIP RAM slack, HIP K/V window/type, версий и release manifest; существующие fork tests сохранены.",
        "why": "Закрепить поведение upstream hotfix и предотвратить потерю fork defaults при будущих merge.",
        "files": ["terminal/tests/terminal/test_inkling_fit_free.py", "terminal/tests/terminal/test_inkling_fit_hip_window.py", "terminal/tests/terminal/test_tui2_023_versions.py", "terminal/tools/test_setup_config.py", "tools/test_release_manifest.py"],
        "setup": None,
    },
]


def run(argv: list[str], cwd: pathlib.Path = CANDIDATE) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True)


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def generate_patches() -> None:
    PATCHES.mkdir(parents=True, exist_ok=True)
    for group in GROUPS:
        files = [path for path in group["files"] if path != "terminal/setup.py"]
        if files:
            result = run(["git", "diff", "--binary", f"{UPSTREAM_BASE}..{UPSTREAM}", "--", *files], cwd=REPO)
            require(result.returncode == 0, result.stderr)
            (PATCHES / f"{group['id']}-upstream.patch").write_text(result.stdout, encoding="utf-8")
        if group["setup"]:
            shutil.copyfile(group["setup"], PATCHES / f"{group['id']}-setup.patch")


def group_patches(group: dict[str, object]) -> list[pathlib.Path]:
    result = []
    for suffix in ("upstream", "setup"):
        path = PATCHES / f"{group['id']}-{suffix}.patch"
        if path.is_file():
            result.append(path)
    return result


def check_mode() -> int:
    require(run(["git", "status", "--porcelain"]).stdout.strip() == "", "candidate worktree must be clean")
    generate_patches()
    rows = []
    for group in GROUPS:
        stats = []
        for patch in group_patches(group):
            checked = run(["git", "apply", "--check", str(patch)])
            require(checked.returncode == 0, f"{group['id']} apply-check failed: {checked.stdout}{checked.stderr}")
            stat = run(["git", "apply", "--stat", str(patch)])
            stats.append({"patch": str(patch), "rc": stat.returncode, "stat": stat.stdout.strip()})
        rows.append({"id": group["id"], "files": group["files"], "patches": stats})
    (OUT / "content-commits-check.json").write_text(json.dumps({"ok": True, "groups": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "groups": len(rows)}, ensure_ascii=False))
    return 0


def commit_message(group: dict[str, object], numstat: str) -> str:
    return f"""{group['subject']}

Что изменено: {group['what']}

Зачем: {group['why']}

Проверки: patches применены по reviewed matrix; git diff --check и staged diff --check пройдены. CPU/static tests, CUDA build и GPU acceptance выполняет A после независимого N review.

numstat:
{numstat.strip()}

---

EN: {group['subject'].replace('Upstream: ', 'Upstream: ')}

What changed: {group['what']}

Why: {group['why']}

Verified: patches applied according to the reviewed matrix; git diff --check and staged diff --check passed. CPU/static tests, CUDA build and GPU acceptance are run by A after independent N review.

numstat:
{numstat.strip()}
"""


def apply_mode() -> int:
    require(run(["git", "status", "--porcelain"]).stdout.strip() == "", "candidate worktree must be clean")
    generate_patches()
    commits = []
    for group in GROUPS:
        for patch in group_patches(group):
            checked = run(["git", "apply", "--check", str(patch)])
            require(checked.returncode == 0, f"{group['id']} apply-check failed: {checked.stdout}{checked.stderr}")
            applied = run(["git", "apply", str(patch)])
            require(applied.returncode == 0, f"{group['id']} apply failed: {applied.stdout}{applied.stderr}")
        diff_check = run(["git", "diff", "--check"])
        require(diff_check.returncode == 0, f"{group['id']} diff-check failed: {diff_check.stdout}{diff_check.stderr}")
        added = run(["git", "add", "--", *group["files"]])
        require(added.returncode == 0, added.stdout + added.stderr)
        staged_check = run(["git", "diff", "--cached", "--check"])
        require(staged_check.returncode == 0, staged_check.stdout + staged_check.stderr)
        numstat = run(["git", "diff", "--cached", "--numstat"]).stdout
        require(bool(numstat.strip()), f"{group['id']} empty commit blocked")
        message = commit_message(group, numstat)
        message_path = OUT / f"msg-{group['id']}.txt"
        message_path.write_text(message, encoding="utf-8")
        leak = run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", str(message_path)], cwd=REPO)
        require(leak.returncode == 0, leak.stdout + leak.stderr)
        committed = run(["git", "commit", "-F", str(message_path)])
        require(committed.returncode == 0, committed.stdout + committed.stderr)
        sha = run(["git", "rev-parse", "HEAD"]).stdout.strip()
        shutil.copyfile(message_path, OUT / f"msg-{sha}.txt")
        commits.append({"id": group["id"], "sha": sha, "subject": group["subject"], "numstat": numstat.strip()})
    (OUT / "content-commits.json").write_text(json.dumps({"ok": True, "commits": commits}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "commits": commits}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["check", "apply"], default="check")
    args = parser.parse_args()
    return check_mode() if args.mode == "check" else apply_mode()


if __name__ == "__main__":
    raise SystemExit(main())
