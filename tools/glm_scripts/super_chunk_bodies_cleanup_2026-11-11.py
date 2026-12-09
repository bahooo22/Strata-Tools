"""Шаг 8 ритуала: испарение файлов тела этого коммита.

Удаляются ровно три имени, созданные этим диалогом, и только если в них сидит заголовок
вердикта N=8: в общем .git параллельный диалог держит свои MSG_*, и снести их — потерять
чужую работу до коммита. Список чужих файлов печатается, но не трогается.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

MARK = "RU: вердикт super-chunk N=8"
NAMES = ("MSG_super8verdict1111", "EN_super8verdict1111")
DIRS = (
    Path("C:/Projects/Strata-3060Ti/engine/.git"),
    Path("C:/Projects/Strata-3060Ti/engine/.git/worktrees/engine-kit-kitall"),
    Path("C:/Projects/Strata-3060Ti/llama.cpp/.git"),
)


def main() -> int:
    problems: list[str] = []
    for d in DIRS:
        ours = [x for x in NAMES if (d / x).exists()]
        foreign = sorted(p.name for p in d.glob("MSG_*") if p.name not in NAMES)
        print(f"{d}: своих {ours or 'нет'}, чужих {len(foreign)}: {foreign or '-'}")
        for name in ours:
            p = d / name
            text = p.read_text(encoding="utf-8", errors="replace")
            if name.startswith("MSG") and MARK not in text:
                problems.append(f"{p}: в теле нет заголовка вердикта — удаление остановлено")
                continue
            size = p.stat().st_size
            os.remove(p)
            print(f"  удалён {name} ({size} Б)")
        left = sorted(p.name for p in dir_path(d) if p.name in NAMES)
        if left:
            problems.append(f"{d}: после уборки остались {left}")
    for p in problems:
        print("РАСХОЖДЕНИЕ: " + p)
    print("ИТОГ: тела испарены" if not problems else f"ИТОГ: расхождений {len(problems)}")
    return 0 if not problems else 1


def dir_path(d: Path):
    return [x for x in d.glob("MSG_*")]


if __name__ == "__main__":
    sys.exit(main())
