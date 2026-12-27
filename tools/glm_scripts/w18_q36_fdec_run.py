#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W18 Q35-ALLPORTS run kit: one strata-q36 serve run with --kv-type, --fdec and extra env, plus the
quality anchor check.  Written 2026-12-25 while the GPU is held by the W23 grid, so it is only the
prepared instrument: the runs themselves happen after the grid frees the card.

Anchor from W17 (glm/2026-12-24_session/grid-rerun/w17/): fp8 and q4_0 both give
gen_sha256 = 5bdc04e8c19cd013d29770efc25ad06ae9ad354af7e0c7458f22ea5b4a48362d on the 32k KAT prompt.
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
RE_ARMED = re.compile(r"fdec armed: (.*)$")
# q36_engine.cu:3215 prints "fdec-check layer N T=D: max_abs %.3e cos %.6f"; the older fa-check route
# prints "fa-check layer N: worst max_abs A, worst cos B" - same measure, two shapes
RE_WORST = re.compile(r"(?:fdec|fa)-check layer (\d+)(?: T=\d+)?: (?:worst )?max_abs ([0-9.eE+-]+),? ?(?:worst )?cos ([0-9.]+)")
ANCHOR = "5bdc04e8c19cd013d29770efc25ad06ae9ad354af7e0c7458f22ea5b4a48362d"


def free_vram_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, timeout=20).stdout.decode("utf-8", "replace")
        return max((int(float(x)) for x in out.split()), default=-1)
    except Exception:
        return -1


def one_run(a, kv_type, fdec, env_extra, tag):
    free = free_vram_mib()
    if a.require_free and 0 <= free < a.require_free:
        print("SKIP %s: free VRAM %d MiB < %d MiB (the W23 grid still holds the card)" % (tag, free, a.require_free))
        return None
    ids = pathlib.Path(a.prompt).read_text(encoding="utf-8").split()
    if a.limit:
        ids = ids[: a.limit]
    req = ("GEN %d deterministic=1 %s\n" % (a.max_new, ",".join(ids))).encode()
    argv = [a.exe, "--serve", "--model", MODEL, "--max-context", str(a.ctx),
            "--fa", "all", "--mtp", "0", "--kv-type", kv_type,
            "--chunk", "128", "--batch", "1", "--prefill", "2048",
            "--super-chunk", str(a.super_chunk), "--att-mb", str(a.att_mb), "--vram-reserve-mib", str(a.reserve)]
    if fdec is not None:
        argv += ["--fdec", str(fdec)]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + CUDA_ROOT + ";" + env.get("PATH", "")
    for pair in env_extra:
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
    rec = {"tag": tag, "kv_type": kv_type, "fdec": fdec, "env": env_extra, "rc": rc, "reserve": a.reserve, "super_chunk": a.super_chunk, "att_mb": a.att_mb,
           "wall_s": round(time.time() - t0, 1), "n_gen": len(gen),
           "gen_sha256": hashlib.sha256("\n".join(map(str, gen)).encode()).hexdigest() if gen else "",
           "gen_head": gen[:12], "done": done,
           "err": next((l for l in outl if l.startswith("ERR")), None),
           "stderr_tail": err.splitlines()[-8:]}
    # the engine prints the arm state separately from the knob value: --fdec out of range (0..1) is dropped
    # silently as "knobs: defaults held", and a route that never armed would make fdec-vs-plain equality trivially true
    armed = next((m.group(1) for l in err.splitlines() if (m := RE_ARMED.search(l))), None)
    rec["armed"] = armed
    rec["fdec_route"] = bool(armed) if fdec == 1 else None
    if fdec == 1 and not armed:
        if "fdec is set but" in err:
            rec["route_miss"] = "kv_type has no FDEC route"
        elif "takes 0 .. 1" in err:
            rec["route_miss"] = "value clamped by knob() but the armed line is missing"
        elif "knobs: defaults held" in err:
            # before the E.cli_fdec bridge the flag never reached knob(), so the engine reported defaults held
            rec["route_miss"] = "flag did not reach the engine (exe predates the --fdec bridge)"
        else:
            rec["route_miss"] = "armed line absent from stderr"
    if "does not fit on this graphics card" in err:
        rec["ctx_reject"] = next((l for l in err.splitlines() if "does not fit" in l), "")[:200]
    worst = [(int(a), float(b), float(c)) for a, b, c in RE_WORST.findall(err)]
    if worst:
        rec["check_layers"] = len(worst)
        rec["check_worst_abs"] = max(w[1] for w in worst)
        rec["check_worst_cos"] = min(w[2] for w in worst)
    if done:
        p = done.split()
        try:
            rec["prompt_tokens"] = int(p[2]); rec["prompt_ms"] = float(p[3]); rec["decode_ms"] = float(p[4])
            rec["pp_tok_s"] = round(int(p[2]) / (float(p[3]) / 1000.0), 1)
            if float(p[4]) > 0 and len(gen) > 1:
                rec["tg_tok_s"] = round((len(gen) - 1) / (float(p[4]) / 1000.0), 1)
        except Exception:
            pass
    rec["anchor_w17"] = rec["gen_sha256"] == ANCHOR
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    (outp.parent / (outp.stem + "." + tag + ".stdout.log")).write_text(out, encoding="utf-8")
    (outp.parent / (outp.stem + "." + tag + ".stderr.log")).write_text(err, encoding="utf-8")
    with open(outp, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec[k] for k in ("tag", "rc", "gen_sha256", "anchor_w17", "fdec_route", "route_miss",
                                          "check_worst_cos", "tg_tok_s", "pp_tok_s", "ctx_reject") if k in rec},
                     ensure_ascii=False))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/build-w18/strata-q36.exe")
    ap.add_argument("--prompt", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new", type=int, default=16)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--require-free", type=int, default=6000, help="MiB of free VRAM needed to start a run (0: run anyway)")
    # at 200k the fp8 KV leaves the streamed prompt path less than the 0.80 GiB its two staging buffers need, and the
    # engine then reads experts from the CPU pool at 59 tok/s; --vram-reserve-mib 0 gives that headroom back
    ap.add_argument("--reserve", default="512", help="value passed to --vram-reserve-mib")
    # staging for the streamed prompt path is super_chunk x 2048 tokens; at 200k fp8 KV the default 8 leaves
    # 0.53 GiB free against the 0.80 GiB the two staging buffers need, and prompts fall to 54 tok/s
    ap.add_argument("--super-chunk", default="8", help="value passed to --super-chunk")
    # the staging pair needs 0.80 GiB and 200k fp8 KV leaves 0.71; --att-mb is the only lever that returns that 90 MiB
    ap.add_argument("--att-mb", default="256", help="value passed to --att-mb")
    ap.add_argument("--matrix", default="accept", help="accept | full | <kv:fdec pairs, comma separated>")
    ap.add_argument("--repeat", type=int, default=1, help="repeat each configuration N times (the fast-32k gate needs 3)")
    ap.add_argument("--check", action="store_true", help="also run the fdec path with STRATA_Q36_FDEC_CHECK=1")
    a = ap.parse_args()
    if a.matrix == "accept":
        plan = [("q4_0", None, []), ("fp8", 0, []), ("fp8", 1, [])]
    elif a.matrix == "full":
        plan = [("q4_0", None, []), ("q8_0", None, []), ("fp8", 0, []), ("fp8", 1, []),
                ("fp8", 1, ["STRATA_Q36_REBALANCE_PARTIAL=1"])]
    else:
        plan = [(t.split(":")[0], (int(t.split(":")[1]) if ":" in t and t.split(":")[1] else None), [])
                for t in a.matrix.split(",")]
    if a.check:
        plan = plan + [(kv, fd, env + ["STRATA_Q36_FDEC_CHECK=1"]) for kv, fd, env in plan if fd == 1]
    seen = []
    for kv, fd, env in plan:
        tag = "%s-fdec%s%s" % (kv, fd if fd is not None else "x", "-chk" if "STRATA_Q36_FDEC_CHECK=1" in env else "")
        for rep in range(1, max(1, a.repeat) + 1):
            seen.append(one_run(a, kv, fd, env, tag if a.repeat <= 1 else "%s-r%d" % (tag, rep)))
    got = [s for s in seen if s]
    if not got:
        print("NO RUNS: the card is busy")
        return 3
    # the verdict: fp8 through FDEC must reproduce the non-FDEC fp8 ids, which reproduce the q4_0 anchor
    base = next((s for s in got if s["kv_type"] == "fp8" and s["fdec"] == 0), None)
    fdec = next((s for s in got if s["kv_type"] == "fp8" and s["fdec"] == 1 and not s["env"]), None)
    q4 = next((s for s in got if s["kv_type"] == "q4_0"), None)
    verdict = {"ran": [s["tag"] for s in got]}
    if base and fdec:
        verdict["fdec_route_armed"] = bool(fdec.get("fdec_route"))
        # equality of ids only means something if the tensor-core route actually ran; without the armed line the
        # two runs share one code path and the comparison is vacuous
        verdict["fdec_equals_plain_fp8"] = (base["gen_sha256"] == fdec["gen_sha256"]
                                           and bool(fdec.get("fdec_route")))
    chk = next((s for s in got if s["tag"].endswith("-chk")), None)
    if chk:
        verdict["fdec_check_worst_cos"] = chk.get("check_worst_cos")
        verdict["fdec_check_worst_abs"] = chk.get("check_worst_abs")
        verdict["fdec_check_layers"] = chk.get("check_layers")
    if q4:
        verdict["q4_anchor"] = q4["anchor_w17"]
    if base:
        verdict["fp8_equals_q4_anchor"] = base["gen_sha256"] == ANCHOR
    if fdec and fdec.get("tg_tok_s") and base and base.get("tg_tok_s"):
        verdict["tg_gain_pct"] = round(100.0 * (fdec["tg_tok_s"] / base["tg_tok_s"] - 1.0), 1)
    print(json.dumps(verdict, ensure_ascii=False))
    return 0 if verdict.get("fdec_equals_plain_fp8", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
