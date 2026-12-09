"""Финальная сверка носителей куска 4: четыре файла, коммит пары, индекс вечера, состояние ветки.

Цифры для отчёта пользователю снимаются здесь, а не пересказываются из памяти (правило 15.10).
Ничего не исполняет: только чтение файловой системы, git и индекса.

Коды выхода: 0 - все четыре носителя на месте и пара закоммичена, 2 - носителя или коммита нет.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / "2026-11-18_session"

# Носитель -> (ожидаемая роль, каталог). Проверка существования, а не «на глаз по имени».
CARRIERS = [
    STAND / "docs" / "plan" / "2026-11-18-q4km-pp-drop.md",
    STAND / "docs" / "plan" / "2026-11-18-q4km-pp-drop.en.md",
    STAND / "engine" / "docs" / "research" / "2026-11-18-q4km-pp-drop.md",
    STAND / "engine" / "docs" / "research" / "2026-11-18-q4km-pp-drop.ru.md",
]


def sh(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main() -> int:
    rc = 0
    print("== носители куска 4 ==")
    for p in CARRIERS:
        if not p.is_file():
            print(f"  НЕТ: {p}")
            rc = 2
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        n_lines = len(text.splitlines())
        n_bytes = p.stat().st_size
        # Размер в теле коммита живёт только для версионированной пары - для неё и печатаем git-сторону.
        inside = "engine" in p.parts
        mark = "в git" if inside else "вне git (docs - не репозиторий)"
        print(f"  {n_lines:>4} стр / {n_bytes:>6} Б  {p.relative_to(STAND)}  [{mark}]")

    print("\n== git: пара заметок ==")
    eng = STAND / "engine"
    _, head = sh(["git", "-C", str(eng), "log", "-1", "--format=%h %p %s"])
    print("  HEAD:", head)
    _, stat = sh(["git", "-C", str(eng), "show", "--numstat", "--format=", "HEAD"])
    print("  numstat HEAD:")
    for line in stat.splitlines():
        print("   ", line)
    _, sb = sh(["git", "-C", str(eng), "status", "-sb"])
    print("  status -sb:", (sb.splitlines() or ["(пусто)"])[0])
    dirty = [x for x in sb.splitlines()[1:] if x.strip()]
    print(f"  грязных записей: {len(dirty)}")
    if dirty:
        rc = 2
    # Хеш, на который ссылается память/runbook, обязан существовать и нести эти два файла.
    files_in_head = stat.splitlines()
    if len(files_in_head) != 2:
        print("  ПРОВАЛ: в HEAD ожидались ровно 2 файла заметки")
        rc = 2

    print("\n== инвентарь вечера ==")
    files = sorted((p for p in SESSION.iterdir() if p.is_file()), key=lambda p: p.name)
    print(f"  glm/2026-11-18_session: файлов {len(files)}, байтов {sum(p.stat().st_size for p in files)}")
    print(f"  msg-*.txt: {[p.name for p in files if p.name.startswith('msg-')]}")
    for name in ("piece4-leak-final.txt", "piece6-index.json", "piece6-fixation.txt"):
        p = SESSION / name
        print(f"  {name}: {'есть, ' + str(p.stat().st_size) + ' Б' if p.is_file() else 'НЕТ'}")

    print("\n== чужие MSG_* в engine/.git (я их не трогаю) ==")
    msgs = sorted(pathlib.Path(eng / ".git").glob("MSG_*"))
    mine = [p.name for p in msgs if "q4kmpair" in p.name]
    print(f"  всего: {len(msgs)}, своих (q4kmpair*): {len(mine)} {mine}")
    if mine:
        print("  ПРОВАЛ: своё тело коммита не убрано")
        rc = 2
    print("\nИТОГ: " + ("носители и коммит на месте" if rc == 0 else "есть расхождение"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
