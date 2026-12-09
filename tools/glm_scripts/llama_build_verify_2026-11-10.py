r"""Префлайт сборки llama-master: есть ли у ninja реальная работа, и чем пахнет текущий бинарь.

    python -X utf8 llama_build_verify_2026-11-10.py

Зачем отдельный скрипт: сборка CUDA — это 4 ядра под завязку и разогрев, а по соседству идёт
живая GPU-сетка. Гонять компиляцию поверх прогонов нельзя — цифры pp/tg перестанут быть
сопоставимы. Поэтому сначала сухой прогон ninja (-n): если работы нет, сборка — no-op и её можно
делать хоть сейчас; если работа есть — скрипт печатает список целей и rc=2, а решение о паузе
GPU-очереди принимает основной сеанс.

Мерки: HEAD форка, грязь дерева, самый свежий отслеживаемый исходник против ggml-cuda.dll,
сухой прогон ninja и SHA-256 бинарей (отпечаток того, что реально измеряется).
"""
from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama-master")
BUILD = ROOT / "build-master"
BIN = BUILD / "bin"
NINJA = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\.venv\Scripts\ninja.exe")
SRC_EXT = {".cu", ".cuh", ".cpp", ".h", ".hpp", ".m", ".mm"}
TARGETS = ["llama-server", "llama-cli"]


def git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit(f"[FAIL] git {' '.join(args)} rc={r.returncode}: {r.stderr.strip()}")
    return r.stdout


def tracked_sources() -> list[pathlib.Path]:
    """Только отслеживаемые файлы: untracked-мусор не должен врать про «источники новее бинаря»."""
    out = []
    for line in git("ls-files").splitlines():
        p = ROOT / line
        if p.suffix.lower() in SRC_EXT and p.exists():
            out.append(p)
    return out


def newest(paths: list[pathlib.Path]) -> tuple[pathlib.Path | None, float]:
    best, ts = None, 0.0
    for p in paths:
        m = p.stat().st_mtime
        if m > ts:
            best, ts = p, m
    return best, ts


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    rc = 0
    print(f"HEAD: {git('rev-parse', 'HEAD').strip()}")
    print(f"relnotes/vers: {git('describe', '--tags', '--always').strip()}")
    dirty = git("status", "--porcelain").strip()
    print(f"грязное дерево: {len(dirty.splitlines()) if dirty else 0} записей")
    if dirty:
        for line in dirty.splitlines()[:10]:
            print("  ", line)

    srcs = tracked_sources()
    newest_src, src_ts = newest(srcs)
    print(f"исходников отслеживаемых: {len(srcs)}, самый свежий: {newest_src}")

    for t in TARGETS:
        exe = BIN / f"{t}.exe"
        dll = BIN / "ggml-cuda.dll"
        if not exe.exists():
            print(f"[FAIL] нет {exe}")
            rc = 1
            continue
        print(f"\n--- {t} ---")
        print(f"exe  {exe} mtime={exe.stat().st_mtime:.0f} sha256={sha256(exe)[:16]}")
        print(f"dll  {dll.name} mtime={dll.stat().st_mtime:.0f} "
              f"sha256={sha256(dll)[:16]} size={dll.stat().st_size}")
        if newest_src and src_ts > dll.stat().st_mtime:
            print(f"[WARN] источник новее ggml-cuda.dll на {src_ts - dll.stat().st_mtime:.0f} с")
            rc = max(rc, 2)

        cmd = [str(NINJA), "-C", str(BUILD), t, "-n"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        lines = [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]
        real = [l for l in lines if not l.startswith("ninja:")]
        print(f"сухой прогон rc={r.returncode} строк={len(lines)}")
        if not real:
            print(f"[OK] {t}: пересобирать нечего — сборка no-op")
        else:
            print(f"[WORK] {t}: целей к пересборке {len(real)}, первые 8:")
            for line in real[:8]:
                print("   ", line)
            rc = max(rc, 2)
        if r.returncode:
            print("stderr:", (r.stderr or "").strip()[:400])
            rc = 1

    print("\nвердикт:", "нет работы — можно фиксировать отпечаток" if rc == 0
          else "есть работа или сбой — совмещать с паузой GPU-очереди")
    return rc


if __name__ == "__main__":
    sys.exit(main())
