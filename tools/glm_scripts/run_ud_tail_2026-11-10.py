r"""Хвост UD-линии: пересъём 80k на mtp 0 и иглы 128k на выровненном профиле.

    python -X utf8 run_ud_tail_2026-11-10.py
    python -X utf8 run_ud_tail_2026-11-10.py --only 80k
    python -X utf8 run_ud_tail_2026-11-10.py --dry-run

Оба шага сняты одним и тем же стендом, что и остальная лесенка, и нужны они потому, что
профили окон правились уже после съёмки:

  1. `strata-ud-iq3s-80k.json` нёс `--mtp 2` при том, что по оси MTP решение принято no-go
     (на рабочих окнах prefill теряет ~9 % на прогреве MTP-блока KV по промпту). В логе 80k
     стоит `drafts accepted 0 of 0`, то есть драфт не срабатывал, но сам флаг остаётся
     отличием от остальных четырёх окон ряда. Правка — `--mtp 0` (лежит в HEAD с 540d64b,
     префлайт `ud_tail_preflight_2026-11-10.py` сверяет HEAD с рабочим файлом), точка
     переснимается; `--att-mb 64` и `--vram-reserve-mib 512` не трогаются: это подобранные по
     окну рычаги decode, они вынесены в таблицу как параметры окна.
  2. `strata-ud-iq3s-128k.json` выровнен по ряду (env `FA_LAYER=all` + `SUPER_CHUNK=4`,
     `--att-mb 256`, `--draft-vocab 8192`) в 04:58, а игла 128k снята в 03:00 — то есть на
     СТАРОМ профиле (4/4 попадания). Без новой иглы прирост +80 % pp (524 → 944) нечем
     доказать как прирост скорости, а не как обмен на качество.

Третий шаг — узлы HauhauCS 80k и 128k — из очереди снят: цепь сделала их сама в 05:21–05:31 на
`--passes 2`, и повтор опроверг гипотезу, ради которой шаг заводился. На 80k первый прогон дал
1089.6 pp, второй 1092.5; на 128k — 907.1 и 906.8, то есть между проходами меньше процента и
холодного page cache здесь нет. Провал 128k (906.8 против 1303.5 на 96k и против 985.8 на более
длинном 160k) — свойство линии на этом железе, пересъёмкой оно не чинится.

Тишина ждётся по портам, а не по таймеру: `run_tail_chain` держит карту, и пересекать её двумя
серверами нельзя — обе стороны получат испорченные pp/tg. Запускаться поэтому надо только после
того, как цепь объявлена завершённой: пауза между её шагами по открытым портам не отличается от
конца цепи, а в такой паузе как раз компилируется llama. Ночью цепь встала на шаге сборки llama
с rc=9009 (`cmake` не в PATH, который даёт vcvars64; настоящий cmake — в
`engine\\.venv\\Lib\\site-packages\\cmake`), живых портов перед этим запуском — 0.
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
GRACE_S = 900
POLL_S = 60
CAP_S = 4 * 3600


def live_ports() -> list[int]:
    return hp.live()


def wait_idle(log) -> bool:
    """Не одна пустая выборка, а тишина длиной в GRACE_S: между шагами цепи порты молчат по минуте."""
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
    print(f"\n===== хвост UD {name} =====", flush=True)
    log.write(f"\n===== {dt.datetime.now():%F %T} {name} =====\n")
    log.flush()
    proc = subprocess.Popen([PY, *args], cwd=str(SCRIPTS), stdout=log, stderr=subprocess.STDOUT, env=ENV)
    rc = proc.wait()
    print(f"===== хвост UD {name}: rc={rc} =====", flush=True)
    log.write(f"===== {name}: rc={rc} =====\n")
    log.flush()
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="80k|needle128k, по умолчанию оба")
    ap.add_argument("--no-wait", action="store_true", help="не ждать тишины")
    ap.add_argument("--dry-run", action="store_true", help="только напечатать команды")
    a = ap.parse_args()
    want = {s.strip() for s in a.only.split(",") if s.strip()}

    needle_out = SESSION / "needle-strata-ud-iq3s-128k-aligned-2026-11-10.jsonl"
    steps = []
    if not want or "80k" in want:
        steps.append(("80k", [str(STRATA / "harness" / "scripts" / "grid_run.py"),
                              "--family", "ud-iq3s", "--windows", "80k", "--passes", "2"]))
    if not want or "needle128k" in want:
        steps.append(("needle128k", [str(SCRIPTS / "needle_run.py"),
                                     "--cfg", "strata-ud-iq3s-128k", "--tokens", "117000",
                                     "--port", "8082", "--positions", "mid,end", "--runs", "2",
                                     "--out", str(needle_out)]))
    if not steps:
        print(f"[FAIL] нет шагов по фильтру {want}")
        return 1

    for name, args in steps:
        print(f"{name}: {' '.join(args)}")
    if a.dry_run:
        return 0

    out = SESSION / f"ud-tail-{dt.date.today():%Y-%m-%d}.log"
    rc_all = 0
    with out.open("a", encoding="utf-8") as log:
        if not a.no_wait:
            if not wait_idle(log):
                return 3
        for name, args in steps:
            rc_all |= run(name, args, log)
    print(f"\n[хвост UD] rc={rc_all}, лог: {out}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
