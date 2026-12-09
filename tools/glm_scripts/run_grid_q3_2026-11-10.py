"""Очередь прогонов на фиксированном движке build-q3 (главная мера 10.11).

Порядок — по ценности, чтобы при обрезке осталась headline-цифра:

  1. сетка UD-IQ3_S (q3) 5 окон × 2 повтора — сам факт ускорения после фикса Q2_K-MMQ;
  2. иглы UD-IQ3_S 96k/128k — качество того же q3 (скорость без качества не результат);
  3. сетка HauhauCS-IQ4_XS? нет — контроль q4: heretic Q4_K_M на ТОМ ЖЕ build-q3;
  4. иглы heretic 96k/128k;
  5. недостающие окна линии эталона — HauhauCS IQ4_XS 80k/128k (сборка build, как 64k/96k/160k).

Каждый шаг пишется в свой JSONL рядом со скриптом; шаг не блокирует следующий (падение
одной модели не должно прятать данные другой), но внутри серии grid_run.py сам
останавливается на первом rc!=0 — вторая точка на уже битом GPU только шум.

    python -X utf8 run_grid_q3_2026-11-10.py            # вся очередь
    python -X utf8 run_grid_q3_2026-11-10.py --only 1,2 # подмножество шагов
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys

# Подпроцессы получают UTF-8 принудительно: .venv-python без этого печатает свои русские строки
# в cp1251, и журнал очереди становится смесью кодировок — Read такой файл уже не открывает.
# Данные (JSONL) это не задевает: они пишутся с encoding="utf-8", а вот человекочитаемый лог — да.
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
STRATA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
HARNESS = STRATA / "harness"
VENV_PY = STRATA / "engine" / ".venv" / "Scripts" / "python.exe"
GRID = HARNESS / "scripts" / "grid_run.py"
NEEDLE_RUN = GLM / "scripts" / "needle_run.py"
CONFIG = HARNESS / "config"
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
NEEDLE = {"96k": 78000, "128k": 117000}
RUNS, POSITIONS = "2", "mid,end"


def say(line: str) -> None:
    print(line, flush=True)


def grid(slug: str, passes: int, windows: list[str] | None = None) -> int:
    cmd = [str(VENV_PY), str(GRID), "--family", slug,
           "--windows", ",".join(windows or WINDOWS), "--passes", str(passes)]
    say(" ".join(cmd))
    return subprocess.run(cmd, cwd=str(HARNESS), env=ENV).returncode


def needle(slug: str, window: str) -> int:
    cfg = f"strata-{slug}-{window}"
    port = json.loads((CONFIG / f"{cfg}.json").read_text(encoding="utf-8"))["port"]
    out = SESSION / f"needle-strata-{slug}-{window}-{dt.date.today():%Y-%m-%d}.jsonl"
    cmd = [sys.executable, str(NEEDLE_RUN), "--cfg", cfg, "--tokens", str(NEEDLE[window]),
           "--port", str(port), "--positions", POSITIONS, "--runs", RUNS, "--out", str(out)]
    say(" ".join(cmd))
    return subprocess.run(cmd, env=ENV).returncode


def steps() -> list[tuple[str, str, object]]:
    out: list[tuple[str, str, object]] = []
    out.append(("1", "сетка ud-iq3s (q3) 5 окон × 2", lambda: grid("ud-iq3s", 2)))
    for w in ("96k", "128k"):
        out.append(("2", f"иглы ud-iq3s {w}", lambda w=w: needle("ud-iq3s", w)))
    out.append(("3", "сетка heretic-q4km (q4, тот же build) 5 окон × 2",
                lambda: grid("heretic-q4km", 2)))
    for w in ("96k", "128k"):
        out.append(("4", f"иглы heretic-q4km {w}", lambda w=w: needle("heretic-q4km", w)))
    # Профили hauhaucs-iq4xs-80k/128k созданы 10.11 по образцу 64k/160k: та же сборка build,
    # reserve 768/1024, FA all + super 4, gate_ram 18. Окна 64k/96k/160k уже лежат в сетке 08.11,
    # переснимать их тем же прогоном — дважды платить за одну и ту же точку.
    out.append(("5", "сетка hauhaucs-iq4xs 80k/128k (недостающие окна линии) x 2",
                lambda: grid("hauhaucs-iq4xs", 2, ["80k", "128k"])))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="номера шагов через запятую, например 1,2")
    a = ap.parse_args()
    wanted = {s.strip() for s in a.only.split(",") if s.strip()}
    SESSION.mkdir(parents=True, exist_ok=True)
    rc_all = 0
    for no, title, fn in steps():
        if wanted and no not in wanted:
            continue
        say(f"\n===== шаг {no}: {title} =====")
        rc = fn()
        rc_all |= rc
        say(f"===== шаг {no}: rc={rc} =====")
    say(f"\n[очередь] rc={rc_all}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
