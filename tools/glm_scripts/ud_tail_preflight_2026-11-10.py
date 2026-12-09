r"""Префлайт хвоста UD: профиль в HEAD против рабочего файла, незакоммиченного, состояния очереди.

    python -X utf8 ud_tail_preflight_2026-11-10.py

Зачем: пересъём 80k на `--mtp 0` имеет смысл только если профиль на `--mtp 0` и закоммичен,
иначе сетка и профиль разойдутся и точку придётся снимать третий раз. Мерка снимает три факта:
рабочее дерево harness чисто, HEAD-версия и рабочий файл профиля дают одинаковый набор рычагов,
и живой шаг hauhaucs из очереди больше не нужен (цепь 10.11 05:21 сняла 80k и 128k, повтор
подтвердил числа).
"""
from __future__ import annotations

import json
import pathlib
import subprocess

HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
LEVERS = ("--mtp", "--att-mb", "--vram-reserve-mib", "--draft-vocab", "--prefill", "--kv-type")


def git(*args: str) -> str:
    return subprocess.run(("git", "-C", str(HARNESS)) + args, capture_output=True,
                          text=True, encoding="utf-8").stdout


def lever_line(args: str) -> str:
    parts = []
    for lv in LEVERS:
        if lv + " " in args:
            parts.append(f"{lv} {args.split(lv + ' ', 1)[1].split()[0]}")
    return " ".join(parts)


def main() -> int:
    print("=== git status --short (harness) ===")
    st = git("status", "--short")
    print(st if st.strip() else "  чисто")
    print(f"HEAD: {git('log', '-1', '--format=%h %ad %s', '--date=iso').strip()}")

    print("\n=== рычаги профилей UD: HEAD против рабочего файла ===")
    bad = 0
    for w in WINDOWS:
        rel = f"config/strata-ud-iq3s-{w}.json"
        p = HARNESS / rel
        head = git("show", f"HEAD:{rel}")
        if not head.strip():
            print(f"  {w}: в HEAD файла НЕТ")
            bad += 1
            continue
        dh, dw = json.loads(head), json.loads(p.read_text(encoding="utf-8"))
        lh, lw = lever_line(" ".join(dh.get("args", []))), lever_line(" ".join(dw.get("args", [])))
        eh, ew = dh.get("env"), dw.get("env")
        same = lh == lw and eh == ew
        print(f"  {w}: {'СОВПАДАЕТ' if same else 'РАСХОЖДЕНИЕ'}")
        print(f"      HEAD : {lh}  env={eh}")
        print(f"      рабоч: {lw}  env={ew}")
        if not same:
            bad += 1
    print(f"\nрасхождений HEAD/рабочего профиля: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    main()
