"""Прогоны парсинга KV-флагов после патча kv-alias: канон, алиасы, ошибки.

    python kv_alias_check.py [--exe PATH] [--ctx 4096] [--pp 4096]

Запускает strata-q36.exe с разными наборами флагов на одной модели, печатает rc, pp/tg,
шину строк про kv и сообщение об ошибке. Контроль — `--kv-type q4_0`.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import time

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"

CASES = [
    ("canon-q4", ["--kv-type", "q4_0"]),
    ("alias-q4", ["--kv", "q4_0"]),
    ("alias-int8", ["--kv", "int8"]),
    ("alias-k8v4", ["--kv", "k8v4"]),
    ("cache-pair-q4", ["--cache-type-k", "q4_0", "--cache-type-v", "q4_0"]),
    ("cache-mismatch", ["--cache-type-k", "q4_0", "--cache-type-v", "q8_0"]),
]


def run(exe: pathlib.Path, flags: list[str], ctx: int, pp: int, tg: int) -> dict:
    cmd = [str(exe), "--native", MODEL, "--max-context", str(ctx), "--chunk", "128", "--batch", "1",
           "--no-graph", "--prefill", "2048", "--mtp", "0", "--bench-pp", str(pp), "--bench-tg", str(tg),
           *flags]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800,
                       cwd=str(ROOT / "engine"))
    out = (r.stdout or "") + (r.stderr or "")
    res = {"rc": r.returncode, "ms": round((time.time() - t0) * 1000.0, 1)}
    m = re.search(r"bench-pp:\s*([\d.]+)\s*tok/s.*?bench-tg:\s*([\d.]+)", out, re.S)
    if m:
        res["pp"], res["tg"] = float(m.group(1)), float(m.group(2))
    for line in out.splitlines():
        low = line.lower()
        if ("kv" in low and ("ignor" in low or "error" in low or "taking" in low or "cache" in low)) or "error" in low:
            res.setdefault("kv", []).append(line.strip()[:180])
    if r.returncode != 0:
        tail = [ln for ln in out.splitlines() if ln.strip()][-3:]
        res["tail"] = tail
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=str(ROOT / "engine" / "build" / "strata-q36.exe"))
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--pp", type=int, default=4096)
    ap.add_argument("--tg", type=int, default=32)
    a = ap.parse_args()
    exe = pathlib.Path(a.exe)
    for name, flags in CASES:
        res = run(exe, flags, a.ctx, a.pp, a.tg)
        print(json.dumps({"case": name, "flags": flags, **res}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
