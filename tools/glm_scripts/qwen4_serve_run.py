#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRID-RERUN: qwen4-abiray serve-protocol runner (based on q4-fp8mix-200k/run_fp8mix_200k.py).

Sends "GEN <max_new> <ids>" on stdin of `strata.exe --serve`, collects "T <id>" lines and "DONE ...".
Writes <out-dir>/<tag>.log and appends a summary record to <out-dir>/summary.jsonl.

Usage: python -X utf8 qwen4_serve_run.py --prompt IDS_TXT --ctx CTX --max-new N --out-dir DIR --tag TAG
       [--exe PATH] [--reserve 256] [--mix fp8] [--spec 2] [--extra "args"] [--window W]
"""
import argparse
import hashlib
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import threading
import time

CUDA = r"F:/CUDA/cuda-13.3/bin/x64"
PACK = r"D:/Strata/packs/qwen4-abiray-iq4"
TRUNK = r"D:/Strata/models/Abiray/trunk-abiray-iq4.gguf"
PLE = r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf"
PROFILE = r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin"
T_RE = re.compile(r"^T (\d+)")
DONE_RE = re.compile(r"^DONE (\d+) (\d+) ([\d.]+) ([\d.]+) (\w+)")
ERR_RE = re.compile(r"^ERR (.*)")


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--ctx", required=True)
    ap.add_argument("--max-new", type=int, default=64)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--exe", default=r"F:/tmp/build-w13-up/strata.exe")
    ap.add_argument("--reserve", type=int, default=256)
    ap.add_argument("--mix", default="fp8")
    ap.add_argument("--spec", type=int, default=2)
    ap.add_argument("--extra", default="")
    ap.add_argument("--window", default="")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    out = pathlib.Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ids = [int(x) for x in pathlib.Path(a.prompt).read_text(encoding="utf-8").split()]
    extra = a.extra.split() if a.extra else []
    args = [a.exe, "--pack", PACK, "--native", TRUNK, "--native-dense-gguf", TRUNK,
            "--ple-gguf", PLE, "--expert-profile", PROFILE, "--expert-cache", "auto",
            "--spec", str(a.spec), "--prefill", "4096", "--ple-io", "direct",
            "--max-context", a.ctx, "--kv", "fp16", "--vram-reserve-mib", str(a.reserve), "--serve"] + extra
    env = os.environ.copy()
    env["PATH"] = CUDA + os.pathsep + env.get("PATH", "")
    if a.mix:
        env["STRATA_Q4_KV_MIX"] = a.mix
    log = out / (a.tag + ".log")
    t0 = time.time()
    print("# %s t0=%s ids=%d ctx=%s kv=fp16 mix=%s reserve=%d" % (a.tag, time.strftime("%H:%M:%S"), len(ids), a.ctx, a.mix or "-", a.reserve), flush=True)
    gen_ids, done_m, err, rc = [], None, None, None
    with open(log, "wb", buffering=0) as fh:
        try:
            p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=str(out))
            fh.write(b"# args: " + " ".join(args).encode("utf-8", "replace") + b"\n")
            deadline = t0 + a.timeout
            q = queue.Queue()
            def _reader():
                try:
                    for line in iter(p.stdout.readline, b""):
                        q.put(line)
                except Exception:
                    pass
                finally:
                    q.put(None)
            gen_bytes = ("GEN %d %s\n" % (a.max_new, ",".join(map(str, ids)))).encode()
            def _writer():
                try:
                    p.stdin.write(gen_bytes)
                    p.stdin.flush()
                except Exception:
                    pass
            threading.Thread(target=_writer, daemon=True).start()
            threading.Thread(target=_reader, daemon=True).start()
            while True:
                remain = deadline - time.monotonic()
                if remain <= 0:
                    err = (err or "") + " | runner: deadline exceeded"
                    break
                try:
                    line = q.get(timeout=min(remain, 5.0))
                except queue.Empty:
                    continue
                if line is None:
                    break
                s = line.decode("utf-8", "replace").strip()
                fh.write(line)
                m = T_RE.match(s)
                if m:
                    gen_ids.append(int(m.group(1)))
                    continue
                m = DONE_RE.match(s)
                if m:
                    done_m = m.groups()
                    break
                m = ERR_RE.match(s)
                if m:
                    err = m.group(1)
                    break
            if p.poll() is None:
                def _quit():
                    try:
                        p.stdin.write(b"QUIT\n")
                        p.stdin.close()
                    except Exception:
                        pass
                threading.Thread(target=_quit, daemon=True).start()
            try:
                rc = p.wait(timeout=120)
            except subprocess.TimeoutExpired:
                p.kill()
                rc = p.wait(timeout=60)
                err = (err or "") + " | runner: kill on timeout"
        except Exception as e:
            err = "runner exception: %r" % e
            rc = -1
    wall = round(time.time() - t0, 1)
    rec = {"run_id": a.tag, "window": a.window, "rc": rc, "wall_s": wall, "n_gen": len(gen_ids),
           "gen_sha256": hashlib.sha256("\n".join(map(str, gen_ids)).encode()).hexdigest() if gen_ids else "",
           "gen_head": gen_ids[:16], "prompt_tokens": len(ids), "ctx": a.ctx, "max_new": a.max_new,
           "reserve": a.reserve, "mix": a.mix, "spec": a.spec, "exe": a.exe, "exe_sha256": sha_file(pathlib.Path(a.exe)),
           "prompt_sha256": hashlib.sha256(" ".join(map(str, ids)).encode()).hexdigest(),
           "done": list(done_m) if done_m else None, "err": err or "", "log": str(log)}
    if done_m:
        # DONE <n> <prompt_ms> <decode_ms> <finish>
        try:
            rec["prompt_ms"] = float(done_m[1]); rec["decode_ms"] = float(done_m[2]); rec["finish"] = done_m[3]
            if rec["prompt_ms"] > 0: rec["pp_tok_s"] = round(len(ids) / (rec["prompt_ms"] / 1000.0), 1)
            if rec["decode_ms"] > 0 and len(gen_ids) > 1:
                rec["tg_tok_s"] = round((len(gen_ids) - 1) / (rec["decode_ms"] / 1000.0), 1)
        except Exception:
            pass
    with open(out / "summary.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec.get(k) for k in ("run_id", "rc", "wall_s", "n_gen", "pp_tok_s", "tg_tok_s", "gen_sha256", "finish", "err")}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
