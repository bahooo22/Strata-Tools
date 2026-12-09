#!/usr/bin/env python3
r"""Применимость profiles-drafts-fix.patch и его эффект: чистая копия черновиков -> patch -p0
-> сверка результата с E:\tmp\drafts-fixed -> разбор, какие ключи и аргументы реально изменились.

Черновики заказчицы не трогаем: работаем только в E:\tmp\drafts-verify.
Запуск: python verify_drafts_patch.py
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

DRAFTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
PATCH = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts-fix.patch")
FIXED = pathlib.Path(r"E:\tmp\drafts-fixed")
WORK = pathlib.Path(r"E:\tmp\drafts-verify")


def rel_patch(text):
    """Заголовки diff -> базовые имена, чтобы patch -p0 бил в рабочую копию, а не в черновики."""
    return re.sub(r"^(---|\+\+\+) [^\t\n]*?profiles-drafts/([^\t\n]+)", r"\1 \2", text, flags=re.M)


def main():
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    names = sorted(p.name for p in DRAFTS.glob("strata-*.json"))
    for n in names:
        shutil.copyfile(DRAFTS / n, WORK / n)
    rp = WORK / "fix.rel.patch"
    rp.write_text(rel_patch(PATCH.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    pr = subprocess.run(["patch", "-p0", "--no-backup-if-mismatch", "-i", rp.name],
                        cwd=str(WORK), capture_output=True, text=True)
    print(f"patch rc={pr.returncode}")
    for line in (pr.stdout + pr.stderr).splitlines():
        if line.strip():
            print("  " + line)

    same, diff = 0, []
    for n in names:
        a, b = (WORK / n).read_bytes(), (FIXED / n).read_bytes()
        if a == b:
            same += 1
        else:
            diff.append(n)
    print(f"\nприменённый патчем текст == исправленные копии: {same}/{len(names)}")
    if diff:
        print("РАСХОЖДЕНИЕ в файлах: " + ", ".join(diff))

    print("\nэффект патча по ключам (черновик -> исправленный):")
    for n in names:
        old = json.loads((DRAFTS / n).read_text(encoding="utf-8"))
        new = json.loads((WORK / n).read_text(encoding="utf-8"))
        keys = sorted(set(old) | set(new))
        changed = [k for k in keys if old.get(k) != new.get(k)]
        if not changed:
            print(f"  {n}: без изменений")
            continue
        print(f"  {n}:")
        for k in changed:
            print(f"    {k}: {old.get(k)!r} -> {new.get(k)!r}")
        if "args" in changed:
            o, w = old.get("args", []), new.get("args", [])
            for i, x in enumerate(w):
                if i >= len(o) or o[i] != x:
                    print(f"    args[{i}]: {o[i] if i < len(o) else '<нет>'!r} -> {x!r}")
    return 0 if not diff and pr.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
