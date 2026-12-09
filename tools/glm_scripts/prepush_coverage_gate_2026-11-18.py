"""Гейт перед force-with-lease: каждый теряемый коммит обязан быть покрыт содержимым в HEAD.

    python prepush_coverage_gate_2026-11-18.py            # оба репозитория
    python prepush_coverage_gate_2026-11-18.py --selftest # мерка обязана ловить посаженный пропуск

Мерка плана: для каждого коммита из `HEAD..origin/<ветка>` взять добавленные строки длиннее
25 символов (`git show -U0 --format=`) и проверить наличие каждой в HEAD (`git grep -q -F --`).
Строка считается покрытой целым совпадением; если целого нет, но есть совпадение по кодовой части
(до хвостового `//`), она считается покрытой кодом и печатается отдельным счётчиком — комментарий
в HEAD имеет право вырасти, содержимое от этого не теряется.
Коды выхода: 0 — потерь нет, 1 — есть непокрытые строки, 2 — проверка не состоялась.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
REPOS = [("engine", STAND / "engine", "origin/main"),
         ("llama.cpp", STAND / "llama.cpp", "origin/master")]
MIN_LEN = 25
# Посаженная находка для --selftest: строка, которой в HEAD гарантированно нет.
PLANTED = "ZZZ_net_zaglushka_net_v_head_9f3c1a7d5e"
TAIL_COMMENT = re.compile(r"\s*//.*$")


def git(repo: pathlib.Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def added_lines(repo: pathlib.Path, sha: str) -> list[str]:
    _, body = git(repo, "show", "-U0", "--format=", sha)
    out = []
    for line in body.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            text = line[1:].strip()
            if len(text) > MIN_LEN:
                out.append(text)
    return out


def covered(repo: pathlib.Path, text: str) -> bool:
    rc, _ = git(repo, "grep", "-q", "-F", "--", text, "HEAD")
    return rc == 0


def classify(repo: pathlib.Path, text: str) -> str:
    if covered(repo, text):
        return "full"
    code = TAIL_COMMENT.sub("", text).strip()
    if code and code != text and len(code) > MIN_LEN and covered(repo, code):
        return "code"
    return "missing"


def measure(repo: pathlib.Path, remote_ref: str) -> tuple[int, dict, list[str]]:
    rc, listing = git(repo, "rev-list", f"HEAD..{remote_ref}")
    if rc:
        return -1, {}, [f"rev-list rc={rc}"]
    shas = [s for s in listing.split() if s]
    tally = {"full": 0, "code": 0, "missing": 0, "lines": 0}
    bad: list[str] = []
    notes: list[str] = []
    for sha in shas:
        for text in added_lines(repo, sha):
            tally["lines"] += 1
            kind = classify(repo, text)
            tally[kind] += 1
            if kind == "code":
                notes.append(f"{sha[:9]}: покрыто кодом без комментария: {text[:70]}")
            elif kind == "missing":
                bad.append(f"{sha[:9]}: {text[:80]}")
    return len(shas), tally, bad + notes


def selftest() -> int:
    """Три контроля: посадка ловится, чужой комментарий не пугает, потеря не отмывается."""
    repo = REPOS[0][1]
    bad: list[str] = []

    if classify(repo, PLANTED) != "missing":
        bad.append("посаженная строка без комментария не классифицирована как missing")
    if classify(repo, PLANTED + "   // zz_hvost") != "missing":
        bad.append("посаженная строка с чужим комментарием прошла как покрытая — ветка 'code' "
                   "отмывает реальную потерю")

    _, hits = git(repo, "grep", "-h", "-m", "1", "-F", " // ", "HEAD", "--", "*.cpp", "*.cu")
    sample = next((line.strip() for line in hits.splitlines()
                   if "//" in line and len(TAIL_COMMENT.sub("", line).strip()) > MIN_LEN), "")
    if not sample:
        bad.append("нет контрольной строки с хвостовым комментарием в HEAD")
    else:
        if classify(repo, sample) != "full":
            bad.append(f" контрольная строка HEAD дана как {classify(repo, sample)}, ожидалось full")
        alien = TAIL_COMMENT.sub("", sample).strip() + "   // zz_control_hvost_9c4b"
        if classify(repo, alien) != "code":
            bad.append(f"строка с подменённым комментарием дана как {classify(repo, alien)}, "
                       "ожидалось code")

    if bad:
        print("САМОТЕСТ ПРОВАЛ:", file=sys.stderr)
        for line in bad:
            print("  " + line, file=sys.stderr)
        return 2
    print("САМОТЕСТ OK: 4 контроля (посадка, посадка+комментарий, целая строка HEAD, "
          "чужой хвостовой комментарий)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--base", action="append", metavar="РЕПО=REF",
                    help="вместо origin/<branch> считать потерянным этот ref - нужно, чтобы "
                         "воспроизвести до-пушевую мерку по тегу-страховке")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    overrides = {}
    for spec in a.base or []:
        key, _, ref = spec.partition("=")
        if not ref:
            print(f"--base ждёт РЕПО=REF, получено {spec!r}", file=sys.stderr)
            return 2
        overrides[key] = ref

    rc_all = 0
    for name, repo, remote_ref in REPOS:
        remote_ref = overrides.get(name, remote_ref)
        if not (repo / ".git").exists():
            print(f"{name}: НЕТ РЕПОЗИТОРИЯ {repo}", file=sys.stderr)
            return 2
        commits, tally, notes = measure(repo, remote_ref)
        if commits < 0:
            print(f"{name}: ПРОВАЛ МЕРКИ {notes}", file=sys.stderr)
            return 2
        _, nm = git(repo, "rev-list", "--no-merges", f"HEAD..{remote_ref}")
        nonmerge = len([s for s in nm.split() if s])
        print(f"{name} [база {remote_ref}]: теряемых коммитов={commits} "
              f"из них not_merge={nonmerge} "
              f"строк={tally['lines']} целых={tally['full']} кодом={tally['code']} "
              f"непокрытых={tally['missing']}")
        for line in notes[:14]:
            print("  " + line)
        if tally["missing"]:
            rc_all = 1
    if rc_all == 0:
        print("ГЕЙТ ЗЕЛЁНЫЙ: потери содержимого нет, перезапись веток безопасна")
    else:
        print("ГЕЙТ КРАСНЫЙ: есть непокрытые строки — force-push их потеряет", file=sys.stderr)
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
