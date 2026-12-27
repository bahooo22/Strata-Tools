#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W26 Q35-KVSTREAM run: one strata-q36 serve run with --kv-stream (off|on) and the tier knobs,
plus the 32k KAT anchor check (5bdc04e8...).  Same serve protocol as the W18/W25 kits.
"""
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
RE_KV = re.compile(r"kv-stream[^\n]*")
ANCHOR = "5bdc04e8c19cd013d29770efc25ad06ae9ad354af7e0c7458f22ea5b4a48362d"


def free_vram_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, timeout=20).stdout.decode("utf-8", "replace")
        return max((int(float(x)) for x in out.split()), default=-1)
    except Exception:
        return -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--prompt", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="run")
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--kv", default="fp8")
    ap.add_argument("--fdec", default=None)
    ap.add_argument("--stream", default="off", choices=["off", "on"])
    ap.add_argument("--resident-layers", default=None)
    ap.add_argument("--ram-mib", default=None)
    ap.add_argument("--ssd-profile", default=None)
    ap.add_argument("--ssd-dir", default=None)
    ap.add_argument("--max-new", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--reserve", default="512")
    ap.add_argument("--super-chunk", default="8")
    ap.add_argument("--att-mb", default="256")
    ap.add_argument("--require-free", type=int, default=5000)
    ap.add_argument("--extra-env", action="append", default=[])
    a = ap.parse_args()
    free = free_vram_mib()
    if a.require_free and 0 <= free < a.require_free:
        print("SKIP: free VRAM %d MiB < %d" % (free, a.require_free))
        return 3
    ids = pathlib.Path(a.prompt).read_text(encoding="utf-8").split()
    if a.limit:
        ids = ids[: a.limit]
    req = ("GEN %d deterministic=1 %s\n" % (a.max_new, ",".join(ids))).encode()
    argv = [a.exe, "--serve", "--model", MODEL, "--max-context", str(a.ctx),
            "--fa", "all", "--mtp", "0", "--kv-type", a.kv,
            "--chunk", "128", "--batch", "1", "--prefill", "2048",
            "--super-chunk", str(a.super_chunk), "--att-mb", str(a.att_mb), "--vram-reserve-mib", str(a.reserve)]
    if a.fdec is not None:
        argv += ["--fdec", str(a.fdec)]
    if a.stream == "on":
        argv += ["--kv-stream", "on"]
    if a.resident_layers is not None:
        argv += ["--kv-resident-layers", str(a.resident_layers)]
    if a.ram_mib is not None:
        argv += ["--kv-ram-mib", str(a.ram_mib)]
    if a.ssd_profile is not None:
        argv += ["--kv-ssd-profile", a.ssd_profile]
    if a.ssd_dir is not None:
        argv += ["--kv-ssd-dir", a.ssd_dir]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    for pair in a.extra_env:
        k, _, v = pair.partition("=")
        env[k] = v
    t0 = time.time()
    try:
        r = subprocess.run(argv, input=req, capture_output=True, timeout=a.timeout, env=env)
        out, err, rc = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"), r.returncode
    except subprocess.TimeoutExpired as e:
        out, err, rc = (e.stdout or b"").decode("utf-8", "replace"), (e.stderr or b"").decode("utf-8", "replace"), -9
    outl = out.splitlines()
    gen = [int(m.group(1)) for l in outl if (m := RE_T.match(l))]
    done = next((l for l in outl if l.startswith("DONE ")), None)
    rec = {"tag": a.tag, "kv_stream": a.stream, "kv": a.kv, "fdec": a.fdec, "ctx": a.ctx,
           "resident_layers": a.resident_layers, "ram_mib": a.ram_mib, "ssd_profile": a.ssd_profile,
           "rc": rc, "wall_s": round(time.time() - t0, 1), "n_gen": len(gen),
           "gen_sha256": hashlib.sha256("\n".join(map(str, gen)).encode()).hexdigest() if gen else "",
           "gen_head": gen[:8], "done": done,
           "err_line": next((l for l in outl if l.startswith("ERR")), None),
           "kv_lines": RE_KV.findall(err)[:6],
           "stderr_tail": err.splitlines()[-6:]}
    if rec["gen_sha256"]:
        rec["anchor_w17"] = rec["gen_sha256"] == ANCHOR
    if done:
        p = done.split()
        try:
            rec["prompt_tokens"] = int(p[2]); rec["prompt_ms"] = float(p[3]); rec["decode_ms"] = float(p[4])
            rec["pp_tok_s"] = round(int(p[2]) / (float(p[3]) / 1000.0), 1)
            if float(p[4]) > 0 and len(gen) > 1:
                rec["tg_tok_s"] = round((len(gen) - 1) / (float(p[4]) / 1000.0), 1)
        except Exception:
            pass
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    (outp.parent / (a.tag + ".stdout.log")).write_text(out, encoding="utf-8")
    (outp.parent / (a.tag + ".stderr.log")).write_text(err, encoding="utf-8")
    with open(outp, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec.get(k) for k in ("tag", "rc", "wall_s", "gen_sha256", "anchor_w17", "pp_tok_s",
                                               "tg_tok_s", "err_line", "kv_lines")}, ensure_ascii=False))
    return 0 if rc == 0 and gen else 1


if __name__ == "__main__":
    raise SystemExit(main())
