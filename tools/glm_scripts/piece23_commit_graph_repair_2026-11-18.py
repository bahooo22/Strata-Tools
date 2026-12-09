"""Лечение битого кэша commit-graph в llama.cpp (находка аудита куска 1: fsck rc=16).

Причина не в объектах: `git commit-graph verify` отвечает
`commit-graph parent list for commit 415e909d... is too long` (rc=1), тогда как в engine та же мерка
даёт rc=0. commit-graph - производный кэш, он пересоздаётся, поэтому правка обратима: битые файлы
НЕ удаляются, а уносятся в артефакты вечера, затем кэш пишется заново.

fsck целиком здесь не запускается: идёт съёмка пары ssd-cw, и тяжёлое чтение индексов по чужому
прогону её пометило бы. Достаточно дешёвой меры verify; полный fsck - после зелёной пары.

Коды: 0 - кэш пересоздан и verify rc=0; 1 - verify по-прежнему падает; 2 - шаг не состоялся.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import shutil
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
REPO = STAND / "llama.cpp"
ART = STAND / "artifacts" / "pre-push-2026-11-18"


def git(*args: str) -> tuple[int, str]:
    p = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr).strip()


def main() -> int:
    info = REPO / ".git" / "objects" / "info"
    print("== что лежит в objects/info до ==")
    targets = []
    top = info / "commit-graph"
    if top.is_file():
        targets.append(top)
    cgd = info / "commit-graphs"
    if cgd.is_dir():
        for p in sorted(cgd.rglob("*")):
            if p.is_file():
                targets.append(p)
    for p in targets:
        st = p.stat()
        m = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d_%H:%M")
        print(f"  {p.relative_to(info)}: {st.st_size} Б, {m}")
    if not targets:
        print("  файлов кэша нет - лечить нечего")
        return 2
    rc, out = git("commit-graph", "verify")
    print(f"\nverify ДО: rc={rc}")
    print("  " + " | ".join(out.splitlines()[-3:]))

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = ART / f"commit-graph-llama-broken-{stamp}"
    dest.mkdir(parents=True, exist_ok=False)
    for p in targets:
        rel = p.relative_to(info)
        to = dest / str(rel).replace("\\", "_") if rel.parent != pathlib.Path(".") else dest / p.name
        shutil.move(str(p), str(to))
        print(f"  унесён: {to} ({to.stat().st_size} Б)")
    print(f"носитель: {dest}")

    rc, out = git("commit-graph", "write", "--reachable")
    print(f"\nwrite --reachable: rc={rc}")
    if rc:
        print("  " + " | ".join(out.splitlines()[-6:]))
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: кэш не записан, возврат файлов из носителя обязателен")
        return 2
    rc, out = git("commit-graph", "verify")
    print(f"verify ПОСЛЕ: rc={rc}")
    for line in out.splitlines()[-4:]:
        print("  " + line)
    rc2, out2 = git("status", "-sb")
    print(f"\nветка: {out2.splitlines()[0] if out2 else 'нет вывода'}")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
