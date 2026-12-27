#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W18 G4 measure: the pinned-memory headroom run kit for strata-q36.

Five load-and-generate configurations, each one full model load, so the run kit is meant for the
window when the GPU is free.  Every stderr is kept next to the jsonl so the headroom sentences can be
re-read without re-running:

  res-default  reserve on, pinned-layers auto      -> "holding N MiB" line, refusals readable
  res-off      STRATA_PIN_RESERVE_MIB=0           -> no headroom lines at all, same gen hash
  pinned0      --pinned-layers 0                   -> soft reserve survives to the arena, so the
                                                      "handed back after the expert arena" line appears
  sim-exhaust  STRATA_TEST_PIN_BUDGET_MIB + _LEFT_KIB -> "[pinned-memory-exhausted]" not a silent abort
  sim-roomy    STRATA_TEST_PIN_BUDGET_MIB=30000     -> "test pinned budget" at READY below the peak,
                                                      which is the only visible half of the hard release
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

MODEL = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
PROMPT = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-20_session/w1-lcm/prompt32k.txt"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin\x64"
CUDA_ROOT = r"F:\CUDA\cuda-13.3\bin"
EXE = r"F:/tmp/build-w18/strata-q36.exe"
ANCHOR = "5bdc04e8c19cd013d29770efc25ad06ae9ad354af7e0c7458f22ea5b4a48362d"

MARKS = {
    "holding": "pinned-memory headroom: holding",
    "handed_soft": "handed back after the expert arena",
    "refused_retry": "was refused; the held headroom is handed back",
    "layer_refused": "page-locking",
    "pageable_sum": "layers stayed pageable",
    "exhausted": "[pinned-memory-exhausted]",
    "sim_budget": "strata: test pinned budget",
    "near_spent": "pinned-memory budget is already nearly spent",
    "host_mem": "host memory:",
    "pinned_count": "expert host memory: ",
}
RE_T = re.compile(r"^T (-?\d+)\s*$")


def count(hay, needle):
    return sum(1 for line in hay.splitlines() if needle in line)


def run_case(a, tag, extra_args, env_pairs, expect):
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + os.pathsep + CUDA_ROOT + os.pathsep + env.get("PATH", "")
    for pair in env_pairs:
        k, _, v = pair.partition("=")
        env[k] = v
    ids = pathlib.Path(PROMPT).read_text(encoding="utf-8").split()[: a.limit]
    req = ("GEN %d deterministic=1 %s\n" % (a.max_new, ",".join(ids))).encode()
    argv = [a.exe, "--serve", "--model", MODEL, "--max-context", str(a.ctx), "--fa", "all", "--mtp", "0",
            "--kv-type", "fp8", "--fdec", "1", "--chunk", "128", "--batch", "1", "--prefill", "2048",
            "--super-chunk", "8", "--att-mb", "256", "--vram-reserve-mib", "512"] + extra_args
    t0 = time.time()
    try:
        r = subprocess.run(argv, input=req, capture_output=True, timeout=a.timeout, env=env)
        out, err, rc = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"), r.returncode
    except subprocess.TimeoutExpired as e:
        out, err, rc = (e.stdout or b"").decode("utf-8", "replace"), (e.stderr or b"").decode("utf-8", "replace"), -9
    gen = [int(m.group(1)) for l in out.splitlines() if (m := RE_T.match(l))]
    import hashlib
    rec = {"tag": tag, "argv": argv[1:], "env": env_pairs, "rc": rc, "wall_s": round(time.time() - t0, 1),
           "n_gen": len(gen),
           "gen_sha256": hashlib.sha256("\n".join(map(str, gen)).encode()).hexdigest() if gen else "",
           "anchor_w17": False, "lines": {k: count(err, v) for k, v in MARKS.items()}}
    rec["anchor_w17"] = rec["gen_sha256"] == ANCHOR
    rec["sim_budget_lines"] = [l for l in err.splitlines() if MARKS["sim_budget"] in l]
    rec["headroom_lines"] = [l for l in err.splitlines() if "pinned-memory" in l or "page-locking" in l]
    rec["pinned_count_line"] = next((l for l in err.splitlines() if MARKS["pinned_count"] in l), None)
    rec["exhausted_lines"] = [l for l in err.splitlines() if MARKS["exhausted"] in l][:3]
    # a refusal is only useful if the engine kept running: the case passes when the process reached READY
    rec["reached_ready"] = any(l.startswith("READY") for l in out.splitlines())
    rec["expect"] = expect
    got = rec["lines"]
    rec["findings"] = [k for k, want in expect.items()
                       if (got.get(k, 0) > 0) != (want == "yes") or (isinstance(want, int) and got.get(k, 0) != want)]
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    (outp.parent / ("headroom.%s.stderr.log" % tag)).write_text(err, encoding="utf-8")
    (outp.parent / ("headroom.%s.stdout.log" % tag)).write_text(out, encoding="utf-8")
    with open(outp, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({"tag": tag, "rc": rc, "ready": rec["reached_ready"], "anchor": rec["anchor_w17"],
                      "lines": rec["lines"], "findings": rec["findings"]}, ensure_ascii=False))
    return rec


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=EXE)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new", type=int, default=2)
    ap.add_argument("--limit", type=int, default=2048)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--only", default="", help="comma separated tag filter")
    a = ap.parse_args()
    cases = [
        ("res-default", [], [], {"holding": "yes", "handed_soft": "maybe", "layer_refused": "maybe",
                                 "exhausted": "no"}),
        # measured 2026-12-25: a layer that does not fit RAM stays pageable whether or not the headroom is armed,
        # so the refusal line is not a property of STRATA_PIN_RESERVE_MIB and may not be asserted away
        ("res-off", [], ["STRATA_PIN_RESERVE_MIB=0"], {"holding": "no", "handed_soft": "no",
                                                       "refused_retry": "no", "layer_refused": "maybe"}),
        # 0 means "pin every layer the driver allows"; -1 means none (q36_engine.cu:4828).  With a full arena the
        # first guarded allocation already consumes the soft reserve, so the arena release line cannot appear.
        ("pinned0", ["--pinned-layers", "0"], [], {"holding": "yes", "handed_soft": "maybe",
                                                   "layer_refused": "maybe"}),
        # sim_budget prints at READY (q36_engine.cu:5796); this case is built to die before READY, so its absence
        # is the expected shape and the exhausted hint is the load-bearing line
        ("sim-exhaust", [], ["STRATA_TEST_PIN_BUDGET_MIB=2600", "STRATA_TEST_PIN_LEFT_KIB=64"],
         {"exhausted": "yes", "sim_budget": "no"}),
        ("sim-roomy", [], ["STRATA_TEST_PIN_BUDGET_MIB=30000"], {"sim_budget": "yes", "holding": "yes"}),
    ]
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c[0] in keep]
    bad = 0
    for tag, extra, env_pairs, expect in cases:
        rec = run_case(a, tag, extra, env_pairs, {k: v for k, v in expect.items() if v != "maybe"})
        if rec.get("findings"):
            bad += 1
    print("HEADROOM %s: cases %d, findings in %d" % ("OK" if bad == 0 else "FINDINGS", len(cases), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
