"""Серия точек llama.cpp по окнам на промпте master.txt (паритет с сеткой Страты 07.11).

    python llama_grid.py --family heretic-q4km \
        --model D:\\Strata\\models\\llmfan46\\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf \
        --windows 64k,80k,96k,128k,160k --passes 1

Числа окна (ctx, символы master.txt, --n-cpu-moe, -ub) совпадают с harness/scripts/grid_run.py и
профилями run_llama_fast_*.bat, поэтому точка llama сопоставима с точкой Страты того же окна.
Каждая точка = один запуск llama-server (live_llama_128k.py): загрузка, greedy-промпт, 256 токенов.
Журнал: glm/<session>/grid-<family>-<date>.jsonl
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

LIVE = pathlib.Path(__file__).with_name("live_llama_128k.py")
GLM = pathlib.Path(__file__).resolve().parent.parent
CTX = {"64k": 65536, "80k": 81920, "96k": 98304, "128k": 131072, "160k": 163840}
CHARS = {"64k": 190000, "80k": 230000, "96k": 260000, "128k": 380000, "160k": 440000}
# ncmoe 33 на всех окнах: при 28/30 остаток VRAM < 0.5 ГиБ и prefill падает в 5-15 раз (08.11).
NCMOE = {"64k": 33, "80k": 33, "96k": 33, "128k": 33, "160k": 33}
UB = {"64k": 2048, "80k": 2048, "96k": 8192, "128k": 8192, "160k": 8192}


def point(args: list[str]) -> dict | None:
    r = subprocess.run([sys.executable, str(LIVE), *args], capture_output=True, text=True, timeout=7200)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    print("  нет JSON в ответе:", (r.stdout + r.stderr)[-400:], flush=True)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--windows", default="64k,80k,96k,128k,160k")
    ap.add_argument("--passes", type=int, default=1)
    ap.add_argument("--ncmoe", type=int, default=0, help="перебитать --n-cpu-moe для всех окон")
    ap.add_argument("--ub", type=int, default=0, help="перебитать -ub для всех окон")
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--port", type=int, default=8081)
    ap.add_argument("--bin", default="")
    ap.add_argument("--out-dir", default=str(GLM / f"{dt.date.today():%Y-%m-%d}_session"))
    a = ap.parse_args()

    windows = [w.strip() for w in a.windows.split(",") if w.strip()]
    unknown = [w for w in windows if w not in CHARS]
    if unknown:
        print(f"[FAIL] нет длины промпта для окон {unknown}; известные: {sorted(CHARS)}")
        return 1
    out_dir = pathlib.Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"grid-{a.family}-{dt.date.today():%Y-%m-%d}.jsonl"
    print(f"{'okno':>6} {'pass':>4} {'ncmoe':>5} {'ub':>5} {'prompt_n':>9} {'pp':>8} {'tg':>7} {'wall':>7}")
    rc = 0
    with out.open("a", encoding="utf-8") as fh:
        for w in windows:
            for p in range(1, a.passes + 1):
                tag = f"{a.family}-{w}-p{p}"
                cmd = ["--model", a.model, "--tag", tag, "--ctx", str(CTX[w]),
                       "--ncmoe", str(a.ncmoe or NCMOE[w]), "--ub", str(a.ub or UB[w]),
                       "--batch", "2048", "--fill", str(CHARS[w]), "--cpt", "1.0",
                       "--n", str(a.gen), "--port", str(a.port)]
                if a.bin:
                    cmd += ["--bin", a.bin]
                print(f"=== {tag} chars={CHARS[w]} ===", flush=True)
                rec = point(cmd)
                if rec is None or rec.get("error"):
                    rc = 1
                    print(f"{w:>6} {p:>4}   FAIL {json.dumps(rec or {}, ensure_ascii=False)}", flush=True)
                    continue
                rec["family"] = a.family
                rec["window"] = w
                rec["pass"] = p
                rec["model_path"] = a.model
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                print(f"{w:>6} {p:>4} {str(a.ncmoe or NCMOE[w]):>5} {str(a.ub or UB[w]):>5} "
                      f"{str(rec.get('prompt_n')):>9} {str(rec.get('pp')):>8} {str(rec.get('tg')):>7} "
                      f"{str(rec.get('seconds')):>7}", flush=True)
    print(f"журнал: {out}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
