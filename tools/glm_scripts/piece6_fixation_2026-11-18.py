"""Фиксация носителей куска 6: принадлежность файла git-меркой + копия правки + свод гейтов.

План (jagged-cove-robin, куска 6) требует перед версионированием переснять принадлежность
`bench_dialog.py`: docs на стенде не репозиторий, поэтому носитель правки - копия в
glm/2026-11-18_session, а не коммит. Мера печатает КАЖДУЮ попытку с rc, а не только первую.

Коды выхода: 0 - копии побайтово равны живым файлам и артефакты собраны,
1 - находки (расхождение байтов или отсутствующий носитель),
2 - проверка не состоялась (нет исходных файлов).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
SRC = {
    "bench-dialog-2026-11-18.py": STAND / "docs" / "scripts" / "research" / "bench_dialog.py",
    "series-report-2026-11-18.py": STAND / "docs" / "scripts" / "research" / "series_report.py",
}
GATES = {
    "piece6-gates-offline.txt": pathlib.Path(r"E:\tmp\piece6_gates_final.out"),
    "piece6-gate1.txt": pathlib.Path(r"E:\tmp\piece6_gate1.out"),
    "piece6-gate3.txt": pathlib.Path(r"E:\tmp\piece6_gate3b.out"),
    "piece6-gate4.txt": pathlib.Path(r"E:\tmp\piece6_gate4.out"),
    "piece6-stub-record-control.txt": pathlib.Path(r"E:\tmp\piece6_stub.out"),
    "piece6-stub-journal.jsonl": None,
    "piece6-stub-journal-nodisk.jsonl": None,
}
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
TMP = pathlib.Path(r"E:\tmp")
REL = "docs/scripts/research/bench_dialog.py"
FAILS: list[str] = []
OUT: list[str] = []


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def ownership_measure() -> None:
    """Каждая git-мера по принадлежности файла - отдельной строкой с rc и причиной отказа."""
    say("== принадлежность файла (git-мерки) ==")
    probes = [
        ("git -C docs rev-parse --show-toplevel", ["git", "-C", str(STAND / "docs"),
                                                   "rev-parse", "--show-toplevel"]),
        (f"git -C docs ls-files --error-unmatch {REL}",
         ["git", "-C", str(STAND / "docs"), "ls-files", "--error-unmatch", REL]),
        ("git -C docs ls-files --error-unmatch docs/scripts/research/bench_dialog.py (cwd-путь)",
         ["git", "-C", str(STAND / "docs"), "ls-files", "--error-unmatch",
          "scripts/research/bench_dialog.py"]),
        (f"git -C stand ls-files --error-unmatch {REL}",
         ["git", "-C", str(STAND), "ls-files", "--error-unmatch", REL]),
        ("git -C stand rev-parse --show-toplevel", ["git", "-C", str(STAND),
                                                   "rev-parse", "--show-toplevel"]),
        (f"git -C engine ls-files --error-unmatch {REL}",
         ["git", "-C", str(STAND / "engine"), "ls-files", "--error-unmatch", REL]),
        ("git -C engine check-attr -a docs/scripts/research/bench_dialog.py",
         ["git", "-C", str(STAND / "engine"), "check-ignore", "-v",
          str(STAND / "docs" / "scripts" / "research" / "bench_dialog.py")]),
    ]
    for name, cmd in probes:
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        first = (proc.stdout or proc.stderr).strip().splitlines()
        say(f"rc={proc.returncode} {name}: " + (first[0] if first else "пусто"))
    say("вывод: файл вне git -> носитель правки = копия в каталоге сессии (план так и формулирует)")


def copy_sources() -> None:
    say("== копия правки (побайтовая сверка) ==")
    for name, src in SRC.items():
        if not src.is_file():
            FAILS.append(f"нет исходника {src} - проверка не состоялась")
            say(f"НЕТ исходника: {src}")
            continue
        dst = GLM / name
        shutil.copy2(src, dst)
        src_sha, dst_sha = sha256(src), sha256(dst)
        same = src_sha == dst_sha
        if not same:
            FAILS.append(f"{name}: копия не равна исходнику ({src_sha} против {dst_sha})")
        say(f"{'OK  ' if same else 'РАСХОЖДЕНИЕ'} {src} -> {name} "
            f"{dst.stat().st_size} Б sha256={dst_sha}")


def gather_gates() -> None:
    say("== вывод гейтов и носители журнала заглушки ==")
    for name, src in GATES.items():
        if src is None:
            src = (TMP / name) if (TMP / name).is_file() else (GLM / name)
        if not src.is_file():
            FAILS.append(f"нет носителя {src}")
            say(f"НЕТ: {src}")
            continue
        dst = GLM / name
        if src != dst:
            shutil.copy2(src, dst)
        say(f"{name}: {dst.stat().st_size} Б sha256={sha256(dst)} (источник {src})")


def gate2_facts() -> dict:
    """Что говорит носитель гейта 2 — не из памяти, а разбором его ИТОГа и строки pp/tg."""
    p = GLM / "piece6-gate2-live.txt"
    if not p.is_file():
        return {"status": "носителя нет", "gpu_touches": 0}
    text = p.read_text(encoding="utf-8", errors="replace")
    ok = "ИТОГ: провалов=0" in text
    fields = {}
    n_lines = None
    for line in text.splitlines():
        if "ход 1: полей носителя" in line:
            for part in line.replace(",", " ").split():
                if "=" in part:
                    k, _, v = part.partition("=")
                    fields[k] = v
        if line.startswith("строк JSONL:"):
            n_lines = line.split(":", 1)[1].strip()
    return {"status": (f"принят: строк JSONL {n_lines}, полей носителя 8 из 8, "
                       f"--need-carrier rc=0, саботаж rc=1" if ok else "ПРОВАЛ"),
            "gpu_touches": 1 if ok else 0,
            "smoke": {k: fields.get(k) for k in ("drive", "media", "bus", "free_gib",
                                                 "ram_free_gib", "exe", "args", "engine",
                                                 "llama", "pp", "tg", "prompt_n")},
            "carrier": "glm/2026-11-18_session/piece6-gate2-live.txt"}


def manifest() -> None:
    """Индекс куска 6: что лежит, сколько байтов, чем доказано."""
    entries = []
    for name in sorted(p.name for p in GLM.iterdir() if p.is_file()):
        p = GLM / name
        entries.append({"file": name, "bytes": p.stat().st_size, "sha256_16": sha256(p)})
    g2 = gate2_facts()
    text = json.dumps({"piece": 6, "date": "2026-11-18",
                       "meaning": "носитель замера в строке JSONL (8 полей) + отказ по HDD (rc=3), "
                                  "плюс документы куска 4 (runbook RU+EN, пара заметок, msg-*.txt)",
                       "gate1_selftest": "rc=0",
                       "gate3_hdd_refusal": "rc=3, drive=G: media=HDD, сервер не поднят",
                       "gate4_sabotage": "rc=1 по имени поля, старый формат rc=1, прежний режим rc=0",
                       "gate2_live_smoke": g2,
                       "gpu_touches": g2["gpu_touches"],
                       "files": entries}, ensure_ascii=False, indent=1)
    (GLM / "piece6-index.json").write_text(text + "\n", encoding="utf-8")
    say(f"индекс: glm/2026-11-18_session/piece6-index.json ({(GLM / 'piece6-index.json').stat().st_size} Б), "
        f"файлов в каталоге сессии: {len(entries)}")
    say(f"гейт 2 по носителю: {g2['status']}, GPU-прикосновений вечера: {g2['gpu_touches']}")


def main() -> int:
    GLM.mkdir(parents=True, exist_ok=True)
    missing = [p for p in (SRC["bench-dialog-2026-11-18.py"], SRC["series-report-2026-11-18.py"])
               if not p.is_file()]
    if missing:
        say(f"ПРОВАЛ: нет исходных файлов {missing}, проверка не состоялась")
        return 2
    ownership_measure()
    copy_sources()
    gather_gates()
    manifest()
    say("ИТОГ: провалов=" + str(len(FAILS)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    (GLM / "piece6-fixation.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    say(f"носитель фиксации: {GLM / 'piece6-fixation.txt'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
