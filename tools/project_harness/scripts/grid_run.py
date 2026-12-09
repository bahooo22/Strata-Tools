"""Серия точек Страты по окнам для одной модели: последовательно, один GPU-прогон за раз.

    python grid_run.py --family heretic [--passes 1] [--windows 64k,80k,96k,128k,160k]

Профили берутся из harness/config/strata-<family>-<window>.json, порты — из самих
профилей (чтобы bat не расходился с config). Длины промпта — те же символы, что в
сетке 07.11 (docs/measurements/grid-2026-11-07.md), чтобы pp/tg были сопоставимы
между моделями: окно меряется одним и тем же master.txt.

Каждая точка — строка JSON из stdout live_strata.py; серии пишутся в
glm/<сегодня>_session/grid-<family>-<date>.jsonl, туда же строки PASSED/FAILED с rc.
Ничего не переупорядочиваем: при первом же FAILED серия останавливается, потому что
следующая точка на том же GPU только добавит шума.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
CONFIG = ROOT / "harness" / "config"
LIVE = ROOT / "harness" / "scripts" / "live_strata.py"
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
# Каталог сессии — сегодняшний: артефакт прогонов должен ложиться рядом со скриптом-сводкой,
# а не в каталог сетки 08.11 (первичники эталона оттуда читаются отдельно, по имени PREV).
OUT_DIR = pathlib.Path(rf"E:\eXample\Documents\Source\Github\_work_with_llm\glm\{dt.date.today():%Y-%m-%d}_session")

# Символы master.txt по окнам — как в сетке 07.11 (KAT IQ4_XS), предсказуемое заполнение.
CHARS = {"64k": 190000, "80k": 230000, "96k": 260000, "128k": 380000, "160k": 440000}
PREFILL = "2048"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True, help="slug профиля: heretic-q4km, llmfan-q5, hauhaucs-iq4xs")
    ap.add_argument("--passes", type=int, default=1)
    ap.add_argument("--windows", default="64k,80k,96k,128k,160k")
    ap.add_argument("--prefill", default=PREFILL)
    a = ap.parse_args()

    windows = [w.strip() for w in a.windows.split(",") if w.strip()]
    unknown = [w for w in windows if w not in CHARS]
    if unknown:
        print(f"[FAIL] нет длины промпта для окон {unknown}; известные: {sorted(CHARS)}")
        return 2

    tag = a.family.replace("-", "")
    out = OUT_DIR / f"grid-{tag}-{dt.date.today():%Y-%m-%d}.jsonl"
    rc_all = 0
    with out.open("a", encoding="utf-8") as fh:
        for order in range(1, a.passes + 1):
            for w in windows:
                cfg_name = f"strata-{a.family}-{w}"
                cfg_path = CONFIG / f"{cfg_name}.json"
                if not cfg_path.exists():
                    print(f"[SKIP] нет профиля {cfg_name}")
                    rc_all = 1
                    continue
                port = json.loads(cfg_path.read_text(encoding="utf-8"))["port"]
                cmd = [str(PY), str(LIVE), cfg_name, a.prefill, str(CHARS[w]), str(port)]
                print(f"=== pass {order} {cfg_name} port={port} chars={CHARS[w]} ===", flush=True)
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", cwd=str(ROOT))
                for line in (proc.stdout or "").splitlines():
                    if line.strip():
                        print(line, flush=True)
                        fh.write(json.dumps({"pass": order, "window": w, "cfg": cfg_name,
                                             "src": line.strip()}, ensure_ascii=False) + "\n")
                for line in (proc.stderr or "").splitlines()[-5:]:
                    if line.strip():
                        print("  stderr:", line.strip(), flush=True)
                fh.write(json.dumps({"pass": order, "window": w, "cfg": cfg_name,
                                     "rc": proc.returncode}, ensure_ascii=False) + "\n")
                fh.flush()
                print(f"--- rc={proc.returncode} ---", flush=True)
                if proc.returncode != 0:
                    print(f"[STOP] серия прервана на {cfg_name}: {out}")
                    return proc.returncode
    print(f"серия завершена, артефакт: {out}")
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
