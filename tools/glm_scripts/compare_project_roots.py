"""Сравнение двух корней Strata-3060Ti: git HEAD, наличие exe, совпадение harness/config.

Отвечает на вопрос, какой путь писать в профилях (C:\\Projects или E:\\...\\Github).
"""
from __future__ import annotations

import filecmp
import pathlib
import subprocess

A = pathlib.Path(r"C:\Projects\Strata-3060Ti")
B = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")


def head(root: pathlib.Path) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD", ],
                           capture_output=True, text=True, timeout=20)
        sha = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=20)
        eng = subprocess.run(["git", "-C", str(root / "engine"), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=20)
        return (f"{r.stdout.strip()}@{sha.stdout.strip()} engine={eng.stdout.strip() or eng.stderr.strip()[:40]}")
    except Exception as e:  # noqa: BLE001
        return f"ошибка: {e}"


for label, root in (("C:", A), ("E:", B)):
    print(f"=== {label} {root} exists={root.exists()} ===")
    print("  head:", head(root))
    for rel in ("engine/build/strata-q36.exe", "llama-master/build-master/bin/llama-server.exe",
                "harness/config/strata-kat-iq4xs-96k.json", "harness/gateway/server.py"):
        p = root / rel
        if p.exists():
            print(f"  {rel}: {p.stat().st_size} Б, mtime {p.stat().st_mtime_ns // 10**9}")
        else:
            print(f"  {rel}: нет")

da, db = A / "harness" / "config", B / "harness" / "config"
if da.exists() and db.exists():
    only_a = sorted({p.name for p in da.glob("*.json")} - {p.name for p in db.glob("*.json")})
    only_b = sorted({p.name for p in db.glob("*.json")} - {p.name for p in da.glob("*.json")})
    diff = [n for n in sorted({p.name for p in da.glob("*.json")} & {p.name for p in db.glob("*.json")})
            if not filecmp.cmp(da / n, db / n, shallow=False)]
    print(f"config: только в C: {only_a}\nconfig: только в E: {only_b}\nconfig: различаются: {diff}")
print("symlink C:", A.is_symlink(), "symlink E:", B.is_symlink())
