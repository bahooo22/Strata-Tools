"""Серия точек матрицы llama.cpp: последовательно гоняет bench_llama_matrix.py.

    python sweep_llama.py --model <gguf> --prefix iq4xs-q8 --ctx 48000 \
        --ncmoe 24,26,28,30,32,34,36,38,40 --ctk q8_0 --ctv q8_0

Пишет E:\\tmp\\sweep-<prefix>.jsonl и печатает таблицу.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

BENCH = pathlib.Path(__file__).with_name("bench_llama_matrix.py")


def run_point(args: list[str]) -> dict | None:
    r = subprocess.run([sys.executable, str(BENCH), *args], capture_output=True, text=True, timeout=1800)
    for line in reversed(r.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    print("  нет JSON в ответе:", (r.stdout + r.stderr)[-300:])
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--ctx", type=int, default=48000)
    ap.add_argument("--ctx-list", default="", help="несколько ctx через запятую; перебор с kv-pairs")
    ap.add_argument("--ncmoe", default="32")
    ap.add_argument("--kv-pairs", default="", help="напр. q8_0/q8_0,q8_0/q4_0: по одному прогону на пару")
    ap.add_argument("--ctk", default="q8_0")
    ap.add_argument("--ctv", default="q8_0")
    ap.add_argument("--ub", type=int, default=512)
    ap.add_argument("--b", type=int, default=2048)
    ap.add_argument("--load-mode", default="none")
    ap.add_argument("--spec", default="")
    ap.add_argument("--repeats", type=int, default=3)
    a = ap.parse_args()

    out = pathlib.Path(r"E:\tmp") / f"sweep-{a.prefix}.jsonl"
    print(f"{'ncmoe':>5} {'ctk':>6} {'ctv':>6} {'ub':>4} {'b':>5} {'pp':>8} {'tg':>7} {'vram':>6} {'ram':>6}")
    pairs: list[tuple[str, str, int, int]] = []
    if a.kv_pairs and a.ctx_list:
        n = int(a.ncmoe.split(",")[0])
        for ctx in [int(x) for x in a.ctx_list.split(",") if x.strip()]:
            for pair in a.kv_pairs.split(","):
                k, v = pair.split("/")
                pairs.append((k.strip(), v.strip(), n, ctx))
    elif a.kv_pairs:
        n = int(a.ncmoe.split(",")[0])
        for pair in a.kv_pairs.split(","):
            k, v = pair.split("/")
            pairs.append((k.strip(), v.strip(), n, a.ctx))
    else:
        for n in [int(x) for x in a.ncmoe.split(",") if x.strip()]:
            pairs.append((a.ctk, a.ctv, n, a.ctx))
    with out.open("a", encoding="utf-8") as fh:
        for ctk, ctv, n, ctx in pairs:
            tag = f"{a.prefix}-c{ctx}-n{n}-{ctk}-{ctv}-{a.ub}-{a.b}"
            res = run_point(["--model", a.model, "--tag", tag, "--ctx", str(ctx), "--ncmoe", str(n),
                             "--ctk", ctk, "--ctv", ctv, "--ub", str(a.ub), "--b", str(a.b),
                             "--load-mode", a.load_mode, "--spec", a.spec, "--repeats", str(a.repeats)])
            if res is None:
                print(f"{ctx:>6} {n:>5} {ctk:>6} {ctv:>6}   FAIL")
                continue
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
            fh.flush()
            tgs = res.get("tg_all") or []
            spread = f"{min(tgs):.1f}-{max(tgs):.1f}" if tgs else "—"
            print(f"{ctx:>6} {n:>5} {ctk:>6} {ctv:>6} {str(res.get('pp_tok_s')):>8} "
                  f"{str(res.get('tg_tok_s')):>7} {spread:>11} {str(res.get('vram_used_mib')):>6}")
    print(f"журнал: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
