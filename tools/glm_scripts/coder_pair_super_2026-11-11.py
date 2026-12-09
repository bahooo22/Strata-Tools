"""Парный контроль super-chunk N=4 против N=8 на 128k и 160k (движок kit-all, att 256).

Зачем: `STRATA_RULES` отдаёт на 128k/160k N=4, потому что шаг «параметры каждого окна» в
`coder_grid_2026-11-11.py` перебирал super 8 только для окон <= 96k (это записано в комментарии
шага 4). При этом шаг «полная сетка» того же дня шёл с N=8 на всех окнах и дал 999,3 pp на 128k
и 922,2 pp на 160k против 912,4 и 837,5 при N=4 — плюс 9,5 % и плюс 10,1 % по pp. Разница лежит
в разных шагах съёмки, поэтому она не пара: здесь те же окна, тот же att 256, та же длина
промпта, по два повтора на каждое значение N, все прогоны одним шагом подряд.

    python -X utf8 coder_pair_super_2026-11-11.py            # 8 прогонов, JSONL + вердикт
    python -X utf8 coder_pair_super_2026-11-11.py --dry       # только показать точки, GPU не трогать

Один GPU-прогон за раз: скрипт отказывается стартовать, если в системе уже живёт serve.server
или strata-q36 (иначе числа снимаются с двух конкурентов, как 08.11).
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import statistics
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("coder_grid", HERE / "coder_grid_2026-11-11.py")
CG = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CG)

SESSION = CG.SESSION
OUT = SESSION / "coder-pair-super-2026-11-11.jsonl"
WINDOWS = (("128k", 131072), ("160k", 163840))
N_VALUES = (4, 8)
ATT = 256
REPEATS = 2
PORT0 = 8120


def gpu_busy() -> list[str]:
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine } "
          "| Where-Object { $_ -match 'serve\\.server|strata-q36\\.exe' }")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True)
    return [x for x in (r.stdout or "").splitlines() if x.strip()]


def med(vals: list[float]) -> float:
    return round(statistics.median(vals), 1)


def main() -> int:
    if "--dry" in sys.argv:
        for w, ctx in WINDOWS:
            for n in N_VALUES:
                for i in range(REPEATS):
                    print("точка %-5s ctx=%-7d att=%d super=%d повтор %d/%d chars=%d"
                          % (w, ctx, ATT, n, i + 1, REPEATS, CG.CHARS[w]))
        print("точек: %d, порт начиная с %d, exe %s" % (len(WINDOWS) * len(N_VALUES) * REPEATS,
                                                        PORT0, CG.EXE))
        return 0
    busy = gpu_busy()
    if busy:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: GPU уже занят чужим прогоном (%d процессов)" % len(busy))
        for x in busy[:3]:
            print("   ", x[:160])
        return 2
    if not CG.EXE.is_file() or not CG.MASTER.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет exe %s или промпта %s" % (CG.EXE, CG.MASTER))
        return 2
    CG.GRID_DIR.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s уже существует — не дописывать поверх прежней серии; "
              "переименуйте архив" % OUT)
        return 2

    got: dict = {}
    port = PORT0
    for i, (w, ctx) in enumerate(WINDOWS):
        for n in N_VALUES:
            for rep in range(REPEATS):
                name = "coder-pair-%s-s%d-r%d" % (w, n, rep + 1)
                print("=== %s: ctx=%d att=%d super=%d chars=%d порт %d ==="
                      % (name, ctx, ATT, n, CG.CHARS[w], port), flush=True)
                rec = CG.run_point("pair", name, ctx, ATT, n, CG.CHARS[w], port)
                with OUT.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                port += 1
                if not rec["ok"]:
                    print("ПРОВАЛ МЕРЫ: %s не снят (%s) — серия не полная" % (name, rec.get("reason")))
                    return 1
                got.setdefault((w, n), []).append(rec)
                print("   pp %.1f  tg %.1f  prompt %s  (%.0f с)"
                      % (rec["pp"], rec["tg"], (rec.get("usage") or {}).get("prompt_tokens"),
                         rec["seconds"]), flush=True)

    print("\n=== сводка парного контроля (att %d, 2 повтора) ===" % ATT)
    lines = []
    bad = 0
    for w, ctx in WINDOWS:
        p4, t4 = med([x["pp"] for x in got[(w, 4)]]), med([x["tg"] for x in got[(w, 4)]])
        p8, t8 = med([x["pp"] for x in got[(w, 8)]]), med([x["tg"] for x in got[(w, 8)]])
        dp, dt = (p8 / p4 - 1) * 100, (t8 / t4 - 1) * 100
        flag = "N=8 берём" if dp >= 4.0 else ("пары равны" if abs(dp) < 4.0 else "N=4 лучше")
        if dp >= 4.0 and t8 + 1.0 < t4:
            flag = "N=8 по pp выше гейта, но tg просел >1 tok/s — решаем по tg"
            bad += 1
        print("   окно %-7d  N=4 %7.1f/%5.1f  N=8 %7.1f/%5.1f  pp %+.1f %%  tg %+.1f %%  -> %s"
              % (ctx, p4, t4, p8, t8, dp, dt, flag))
        print("      повторы pp: N=4 %s  N=8 %s" % (sorted(round(x["pp"], 1) for x in got[(w, 4)]),
                                                    sorted(round(x["pp"], 1) for x in got[(w, 8)])))
        lines.append({"window": ctx, "s4": [p4, t4], "s8": [p8, t8],
                      "pp_pct": round(dp, 1), "tg_pct": round(dt, 1), "flag": flag})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    (SESSION / "coder-pair-super-2026-11-11.json").write_text(
        json.dumps(lines, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\nсводка: %s" % (SESSION / "coder-pair-super-2026-11-11.json"))
    if bad:
        print("ГЕЙТ НЕ ОДНОЗНАЧЕН: по pp гейт пройден, но decode просёл — смотрите строки выше")
    print("ПАРНЫЙ КОНТРОЛЬ: %d точек снято одним шагом, JSONL %s"
          % (sum(len(v) for v in got.values()), OUT))
    return 0


sys.exit(main())
