r"""Самопоследовательный хвост вечера: дождаться GPU, затем два независимых конвейера подряд.

    python -X utf8 run_tail_chain_2026-11-10.py
    python -X utf8 run_tail_chain_2026-11-10.py --only hauhaucs

Зачем: A/B-серии (`finish_strata_2026-11-10.py`) идут на том же одном GPU и занимают его дольше
часа. Пускать за ними сетку HauhauCS и llama-очередь «вслепую» нельзя — два сервера на одной
карте портят pp и tg обеим сторонам, а вывод «оптимизация не дала эффекта» после такого нельзя
ни опубликовать, ни опровергнуть. Поэтому цепочка ждёт тишины по портам, а не по таймеру.

Порядок внутри цепочки:

  1. hauhaucs 80k/128k (шаг 5 очереди q3) — два окна по два прохода, закрывают дыры линии
     эталонной модели в общей сетке;
  2. сборка llama-server/llama-cli + отпечаток бинарей — специально ПОСЛЕ п. 1: четыре CPU-потока
     компилятора во время замера сдвигают pp/tg движка, поэтому сборка не должна идти параллельно
     ни с одним прогоном;
  3. сетки llama heretic (2 прохода), hauhaucs (2), ud (1) — закрывают последнюю дыру оси
     «llama форка, heretic Q4_K_M» на 160k и переснимают остальные окна уже с метками
     ncmoe/ctx/bin.

Выводы A/B читаются из JSONL вручную (`ab_read_2026-11-10.py`) и в этой цепочке не участвуют:
здесь нет ни выбора победителя, ни правки профилей — только съёмка запланированных точек.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import pathlib
import subprocess
import sys
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
sys.path.insert(0, str(SCRIPTS))
import harness_ports as hp  # noqa: E402  — единый список наблюдаемых портов
SESSION = GLM / f"{dt.date.today():%Y-%m-%d}_session"
STRATA = pathlib.Path(r"C:\Projects\Strata-3060Ti")
PY = sys.executable
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
GRACE_S = 900          # после последней живой точки ждём ещё столько, прежде чем поверить тишине
POLL_S = 60
CAP_S = 4 * 3600       # ceiling: вечер не должен превратиться в бессрочное ожидание


def live_ports() -> list[int]:
    """Живые порты — из единого модуля `harness_ports.py` (тот же список, что у всей очереди)."""
    return hp.live()


def wait_idle(log) -> bool:
    """Ждать тишины: не один пустой замер, а две пустые выборки подряд через GRACE_S."""
    t0 = time.time()
    quiet_since = None
    while time.time() - t0 < CAP_S:
        live = live_ports()
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        if live:
            quiet_since = None
            print(f"[{stamp}] GPU занят: {live}", flush=True)
        else:
            if quiet_since is None:
                quiet_since = time.time()
                print(f"[{stamp}] тишина, подтверждаю через {GRACE_S} с", flush=True)
            elif time.time() - quiet_since >= GRACE_S:
                print(f"[{stamp}] GPU свободен {int(time.time() - quiet_since)} с — пускаю", flush=True)
                return True
        log.write(f"{stamp} live={live}\n")
        log.flush()
        time.sleep(POLL_S)
    print("[FAIL] ожидание не состоялось: превышен потолок")
    return False


def run(name: str, args: list[str], log) -> int:
    print(f"\n===== цепочка {name} =====", flush=True)
    log.write(f"\n===== {dt.datetime.now():%F %T} {name} =====\n")
    log.flush()
    proc = subprocess.Popen([PY, *args], cwd=str(SCRIPTS), stdout=log, stderr=subprocess.STDOUT,
                            env=ENV)
    rc = proc.wait()
    print(f"===== цепочка {name}: rc={rc} =====", flush=True)
    log.write(f"===== {name}: rc={rc} =====\n")
    log.flush()
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="hauhaucs|llama, по умолчанию оба")
    ap.add_argument("--no-wait", action="store_true", help="не ждать тишины (для сухой проверки)")
    a = ap.parse_args()
    want = {s.strip() for s in a.only.split(",") if s.strip()}

    steps = []
    if not want or "hauhaucs" in want:
        steps.append(("hauhaucs", [str(SCRIPTS / "run_grid_q3_2026-11-10.py"), "--only", "5"]))
    if not want or "llama" in want:
        steps.append(("llama", [str(SCRIPTS / "run_llama_gaps_2026-11-10.py")]))
    if not steps:
        print(f"[FAIL] нет шагов по фильтру {want}")
        return 1

    out = SESSION / f"tail-chain-{dt.date.today():%Y-%m-%d}.log"
    rc_all = 0
    with out.open("a", encoding="utf-8") as log:
        if not a.no_wait:
            if not wait_idle(log):
                return 3
        for name, args in steps:
            rc = run(name, args, log)
            rc_all |= rc
            if rc and name == "hauhaucs" and "llama" in dict(steps):
                # дыра линии эталона остаётся, но llama-ось от этого не зависит: продолжаем
                print("[WARN] hauhaucs не закрыт, llama-часть идёт отдельно")
    print(f"\n[цепочка] rc={rc_all}, лог: {out}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
