#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRID-RERUN: nemotron (ThinkingCap) CLI runner — one point of the grid (window, gen budget, KV fp8 mix)."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import time

MODEL = r"D:/Strata/models/mradermacher/ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = r"F:/CUDA/cuda-13.3/bin/x64"
RE_GEN = re.compile(r"^gen\[\d+\] id=(\d+)", re.M)
RE_STEP = re.compile(r"^gen\[\d+\] step ([\d.]+)s", re.M)
RE_PP = re.compile(r"prompt total: ([\d.]+)s \((\d+) tokens, ([\d.]+) tok/s\)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/build-w13-up/strata.exe")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--ctx", required=True)
    ap.add_argument("--max-new", type=int, default=256)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--window", default="")
    ap.add_argument("--sparse", default="")
    ap.add_argument("--kv-mix", default="fp8")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    out = pathlib.Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = CUDA + ";" + env.get("PATH", "")
    if a.kv_mix:
        env["STRATA_NEMO_KV_MIX"] = a.kv_mix
    if a.sparse:
        env["STRATA_NEMO_SPARSE"] = a.sparse
    else:
        env.pop("STRATA_NEMO_SPARSE", None)
    argv = [a.exe, "--cuda", "--model", MODEL, "--prompt-ids-file", a.prompt, "--max-ctx", str(a.ctx),
            "--max-new", str(a.max_new), "--vram-frac", "0.96", "--timing"]
    t0 = time.time()
    r = subprocess.run(argv, capture_output=True, timeout=a.timeout, env=env)
    wall = round(time.time() - t0, 1)
    text = r.stdout.decode("utf-8", "replace") + "\n" + r.stderr.decode("utf-8", "replace")
    (out / (a.tag + ".log")).write_text(text, encoding="utf-8")
    toks = [int(m.group(1)) for m in RE_GEN.finditer(text)]
    steps = [float(x) for x in RE_STEP.findall(text)]
    pp = RE_PP.search(text)
    rec = {"tag": a.tag, "window": a.window, "rc": r.returncode, "wall_s": wall, "n_gen": len(toks),
           "gen_sha256": hashlib.sha256("\n".join(map(str, toks)).encode()).hexdigest() if toks else "",
           "gen_head": toks[:8], "kv_mix": a.kv_mix, "sparse": a.sparse or "0",
           "exe_sha256": hashlib.sha256(pathlib.Path(a.exe).read_bytes()).hexdigest()}
    if pp:
        rec.update(prompt_s=float(pp.group(1)), prompt_tokens=int(pp.group(2)), pp_tok_s=float(pp.group(3)))
    if steps:
        s = sorted(steps)
        rec.update(steps_n=len(steps), step_median_s=s[len(s) // 2], step_mean_s=round(sum(s) / len(s), 4),
                   tg_tok_s_from_median=round(1.0 / s[len(s) // 2], 2))
    with open(out / "summary_nemo.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec.get(k) for k in ("tag", "rc", "wall_s", "n_gen", "pp_tok_s", "step_median_s", "tg_tok_s_from_median", "gen_sha256", "kv_mix", "sparse")}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
