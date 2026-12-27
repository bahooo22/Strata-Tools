#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""q36 serve runner for the W12 Q36-F16LO fast-32k gates.

The engine is launched DETACHED with the GEN request pre-written to its stdin
file (serve protocol: READY / GEN / T / DONE, see q36_engine.cu run()), so a
run that outlives the 540 s shell slice still survives. Collection polls the
response logs in the foreground.

usage:
  python run_q36_fast32k_side.py launch --side off --exe F:/tmp/build-w12-off-1221/strata-q36.exe \
      --out-dir <glm session dir> --run-id 01 [--max-new 64] [--ctx 32768] [--limit N] [--prompt PATH]
  python run_q36_fast32k_side.py collect --side off --out-dir <dir> --run-id 01 [--wait 450]

exit codes (collect): 0 complete, 1 failed (ERR / process died without DONE), 3 still running.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
PROMPT32K = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin\x64"
CUDA_ROOT = r"F:\CUDA\cuda-13.3\bin"

DETACHED = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW

RE_T = re.compile(r"^T (-?\d+)\s*$")
RE_DONE = re.compile(
    r"^DONE (\d+) (\d+) ([\d.]+) ([\d.]+) (\S+) (\d+) (\d+) (\d+) \d+ \d+ \d+ \d+ [\d.]+ (\d+) \d+\s*$")
RE_FA = re.compile(r"^fa: layer (\d+) T=(\d+) P=(\d+) p0=(\d+) tile=(\d+)\s*$")
RE_TIMING = re.compile(
    r"^strata serve: session \d+: prompt (\d+) tokens = (\d+) reused \+ (-?\d+) read in (\d+) ms "
    r"\(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\), drafts accepted (\d+) of (\d+) \((\S+)\)")


def paths(out_dir, side, run_id):
    base = os.path.join(out_dir, f"{side}-run{run_id}")
    return {
        "stdin": base + "-stdin.txt",
        "stdout": base + "-response.log",
        "stderr": base + "-stderr.log",
        "meta": base + "-meta.json",
        "result": base + "-result.json",
    }


def engine_env(side):
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    env["STRATA_Q36_FA_LOG"] = "1"
    if side == "on":
        env["STRATA_Q36_F16LO"] = "1"
    return env


def cmd_launch(a):
    with open(a.prompt, "r", encoding="utf-8") as f:
        ids = f.read().split()
    total = len(ids)
    if a.limit:
        ids = ids[: a.limit]
    req = "GEN %d deterministic=1 %s\n" % (a.max_new, ",".join(ids))
    p = paths(a.out_dir, a.side, a.run_id)
    os.makedirs(a.out_dir, exist_ok=True)
    for suffix in ("stdin", "stdout", "stderr"):
        if os.path.exists(p[suffix]):
            os.remove(p[suffix])
    with open(p["stdin"], "w", encoding="utf-8", newline="\n") as f:
        f.write(req)
    argv = [a.exe, "--serve", "--model", MODEL, "--max-context", str(a.ctx),
            "--fa", "all", "--mtp", "0", "--kv-type", "q4_0",
            "--chunk", "128", "--batch", "1", "--prefill", "2048",
            "--super-chunk", "8", "--att-mb", "256", "--vram-reserve-mib", "512"]
    exe_sha = hashlib.sha256(open(a.exe, "rb").read()).hexdigest()
    meta = {
        "side": a.side, "run_id": a.run_id, "argv": argv, "env_side_keys":
            (["STRATA_Q36_F16LO=1"] if a.side == "on" else []),
        "exe_sha256": exe_sha, "exe_bytes": os.path.getsize(a.exe),
        "prompt_ids_total": total, "prompt_ids_used": len(ids),
        "max_new": a.max_new, "ctx": a.ctx, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    with open(p["stdin"], "rb") as fin, open(p["stdout"], "wb") as fout, open(p["stderr"], "wb") as ferr:
        proc = subprocess.Popen(argv, env=engine_env(a.side), stdin=fin, stdout=fout,
                                stderr=ferr, creationflags=DETACHED)
    meta["pid"] = proc.pid
    with open(p["meta"], "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("LAUNCHED pid=%d side=%s run=%s ids=%d req_bytes=%d" %
          (proc.pid, a.side, a.run_id, len(ids), len(req.encode())))
    print("stdout -> %s" % p["stdout"])
    print("stderr -> %s" % p["stderr"])
    return 0


def alive(pid):
    r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                       capture_output=True, timeout=30)
    return str(pid).encode() in r.stdout  # tasklist prints in the OEM codepage; bytes avoid the decode


def kill(pid):
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=30)


def cmd_collect(a):
    p = paths(a.out_dir, a.side, a.run_id)
    meta = json.load(open(p["meta"], encoding="utf-8"))
    pid = meta["pid"]
    deadline = time.time() + a.wait
    result = {"side": a.side, "run_id": a.run_id, "pid": pid, "complete": False}
    while True:
        out_lines = open(p["stdout"], "r", encoding="utf-8", errors="replace").read().splitlines() \
            if os.path.exists(p["stdout"]) else []
        err_lines = open(p["stderr"], "r", encoding="utf-8", errors="replace").read().splitlines() \
            if os.path.exists(p["stderr"]) else []
        done = next((l for l in out_lines if l.startswith("DONE ")), None)
        err = next((l for l in out_lines if l.startswith("ERR")), None)
        ready = next((l for l in out_lines if l.startswith("READY ")), None)
        gen_ids = [int(m.group(1)) for l in out_lines if (m := RE_T.match(l))]
        tiles = sorted({int(m.group(5)) for l in err_lines if (m := RE_FA.match(l))})
        fa_layers = sum(1 for l in err_lines if RE_FA.match(l))
        timing = next((RE_TIMING.match(l) for l in err_lines if RE_TIMING.match(l)), None)
        result.update(ready=ready, tiles_seen=tiles, fa_log_lines=fa_layers,
                      n_gen_lines=len(gen_ids))
        if done:
            m = RE_DONE.match(done)
            if not m:
                result.update(complete=True, ok=False, error="DONE unparsed: " + done)
            else:
                result.update(complete=True, ok=True,
                              produced=int(m.group(1)), prompt_tokens=int(m.group(2)),
                              prompt_ms=float(m.group(3)), decode_ms=float(m.group(4)),
                              finish=m.group(5), accepted=int(m.group(6)), offered=int(m.group(7)),
                              reuse=int(m.group(8)), fresh=int(m.group(9)),
                              gen_ids=gen_ids, gen_sha256=hashlib.sha256(
                                  "\n".join(map(str, gen_ids)).encode()).hexdigest())
                if timing:
                    result.update(err_prompt_tokens=int(timing.group(1)), err_reused=int(timing.group(2)),
                                  err_fresh=int(timing.group(3)), pp_ms=int(timing.group(4)),
                                  pp_toks=float(timing.group(5)), tg_count=int(timing.group(6)),
                                  tg_ms=int(timing.group(7)), tg_toks=float(timing.group(8)))
        elif err:
            result.update(complete=True, ok=False, error=err)
        elif not alive(pid):
            result.update(complete=True, ok=False, error="process died without DONE (see stderr)")
        elif time.time() >= deadline:
            result.update(complete=False, error="timeout: still running")
            break
        else:
            time.sleep(5)
            continue
        break
    with open(p["result"], "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    if result.get("complete"):
        if result["ok"]:
            print("COMPLETE side=%s run=%s produced=%d prompt_tokens=%d prompt_ms=%.0f decode_ms=%.0f "
                  "pp=%.1f tok/s tg=%.1f tok/s tiles=%s sha=%s" %
                  (a.side, a.run_id, result["produced"], result["prompt_tokens"], result["prompt_ms"],
                   result["decode_ms"], result.get("pp_toks", -1), result.get("tg_toks", -1),
                   result["tiles_seen"], result["gen_sha256"][:16]))
            if alive(pid):
                kill(pid)
                print("(engine killed after DONE)")
            return 0
        print("FAILED side=%s run=%s: %s" % (a.side, a.run_id, result.get("error")))
        print("last stderr: %s" % (open(p["stderr"], encoding="utf-8", errors="replace")
                                   .read().splitlines()[-1] if os.path.getsize(p["stderr"]) else "<empty>"))
        return 1
    print("RUNNING side=%s run=%s pid=%d (collect --wait again)" % (a.side, a.run_id, pid))
    return 3


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("launch")
    l.add_argument("--side", choices=["off", "on"], required=True)
    l.add_argument("--exe", required=True)
    l.add_argument("--out-dir", required=True)
    l.add_argument("--run-id", required=True)
    l.add_argument("--max-new", type=int, default=64)
    l.add_argument("--ctx", type=int, default=32768)
    l.add_argument("--limit", type=int, default=0)
    l.add_argument("--prompt", default=PROMPT32K)
    l.set_defaults(fn=cmd_launch)
    c = sub.add_parser("collect")
    c.add_argument("--side", choices=["off", "on"], required=True)
    c.add_argument("--out-dir", required=True)
    c.add_argument("--run-id", required=True)
    c.add_argument("--wait", type=int, default=450)
    c.set_defaults(fn=cmd_collect)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())