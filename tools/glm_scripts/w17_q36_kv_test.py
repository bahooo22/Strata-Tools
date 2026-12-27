#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W17 Q35-PORT test: run strata-q36.exe (serve protocol) with a chosen --kv-type and report gen ids + timing."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time

MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin\x64"
CUDA_ROOT = r"F:\CUDA\cuda-13.3\bin"
RE_T = re.compile(r"^T (-?\d+)\s*$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/build-w13-up/strata-q36.exe")
    ap.add_argument("--kv-type", default="q4_0")
    ap.add_argument("--max-new", type=int, default=16)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--prompt", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=500)
    a = ap.parse_args()
    ids = pathlib.Path(a.prompt).read_text(encoding="utf-8").split()
    if a.limit:
        ids = ids[: a.limit]
    req = ("GEN %d deterministic=1 %s\n" % (a.max_new, ",".join(ids))).encode()
    argv = [a.exe, "--serve", "--model", MODEL, "--max-context", str(a.ctx),
            "--fa", "all", "--mtp", "0", "--kv-type", a.kv_type,
            "--chunk", "128", "--batch", "1", "--prefill", "2048",
            "--super-chunk", "8", "--att-mb", "256", "--vram-reserve-mib", "512"]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    t0 = time.time()
    try:
        r = subprocess.run(argv, input=req, capture_output=True, timeout=a.timeout, env=env)
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
        rc = r.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace")
        err = (e.stderr or b"").decode("utf-8", "replace")
        rc = -9
    wall = round(time.time() - t0, 1)
    outl = out.splitlines()
    gen = [int(m.group(1)) for l in outl if (m := RE_T.match(l))]
    done = next((l for l in outl if l.startswith("DONE ")), None)
    errl = next((l for l in outl if l.startswith("ERR")), None)
    rec = {"kv_type": a.kv_type, "rc": rc, "wall_s": wall, "n_gen": len(gen),
           "gen_sha256": hashlib.sha256("\n".join(map(str, gen)).encode()).hexdigest() if gen else "",
           "gen_head": gen[:12], "done": done, "err": errl, "stderr_tail": err.splitlines()[-6:]}
    if done:
        p = done.split()
        try:
            rec["prompt_tokens"] = int(p[2]); rec["prompt_ms"] = float(p[3]); rec["decode_ms"] = float(p[4])
            rec["pp_tok_s"] = round(int(p[2]) / (float(p[3]) / 1000.0), 1)
            if float(p[4]) > 0 and len(gen) > 1:
                rec["tg_tok_s"] = round((len(gen) - 1) / (float(p[4]) / 1000.0), 1)
            rec["finish"] = p[5] if len(p) > 5 else ""
        except Exception:
            pass
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.with_suffix(".stdout.log").write_text(out, encoding="utf-8")
    outp.with_suffix(".stderr.log").write_text(err, encoding="utf-8")
    with open(str(outp.with_suffix(".json")) + "l", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
