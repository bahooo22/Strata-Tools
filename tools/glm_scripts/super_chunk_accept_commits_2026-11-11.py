"""Приёмка трёх коммитов вердикта N=8: тело из истории, numstat и скан утечек.

Тело коммита — единственная поверхность, которая не попадает ни в какой diff, поэтому его
снимают из `git log -1 --format=%B`, а не доверяют исходному файлу: -F мог подставить файл
не того дерева. Сверка numstat доказывает, что в коммит легли ровно шесть правленых копий.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Projects/Strata-3060Ti")
OUT = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
LEAK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")

TREES = {
    "engine": ROOT / "engine",
    "kit-all": ROOT / "engine-kit-kitall",
    "llama.cpp": ROOT / "llama.cpp",
}
EXPECT = {"full": (2, 2), "strata": (8, 4)}


def run(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} в {cwd} вернул {r.returncode}: {r.stderr.strip()}")
    return r.stdout


def main() -> int:
    problems: list[str] = []
    bodies: list[Path] = []
    for name, cwd in TREES.items():
        log = run(cwd, "log", "-1", "--format=%h %p %s").strip()
        body = run(cwd, "log", "-1", "--format=%B")
        short = log.split()[0]
        art = OUT / f"msg-{short}.txt"
        art.write_text(body, encoding="utf-8", newline="")
        bodies.append(art)
        print(f"[{name}] {log}")
        print(f"[{name}] тело -> {art.name} ({art.stat().st_size} Б)")
        nums = {}
        for line in run(cwd, "show", "--numstat", "--format=", "HEAD").splitlines():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            add, rem, path = parts
            nums[path] = (int(add), int(rem))
        if len(nums) != 6:
            problems.append(f"[{name}] в коммите {len(nums)} файлов, ожидалось 6")
        for path, pair in sorted(nums.items()):
            key = "strata" if "strata-fork-report" in path else "full"
            if pair != EXPECT[key]:
                problems.append(f"[{name}] {path}: {pair} вместо {EXPECT[key]}")
        print(f"[{name}] numstat: " + ", ".join(f"{p} {a}/{d}" for p, (a, d) in sorted(nums.items())))
        porcelain = run(cwd, "status", "--porcelain").strip()
        print(f"[{name}] porcelain после коммита: {'пусто' if not porcelain else repr(porcelain[:200])}")
        if porcelain:
            problems.append(f"[{name}] незакоммиченные правки: {porcelain.splitlines()}")

    for b in bodies:
        r = subprocess.run([sys.executable, "-X", "utf8", str(LEAK), "--prose", str(b)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()][-1:]
        print(f"leakcheck {b.name}: rc={r.returncode} {tail[0] if tail else 'без вывода'}")
        if r.returncode != 0:
            problems.append(f"тело {b.name}: скан не зелёный (rc={r.returncode})")

    for p in problems:
        print("РАСХОЖДЕНИЕ: " + p)
    print("ИТОГ: приёмка чистая" if not problems else f"ИТОГ: расхождений {len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
