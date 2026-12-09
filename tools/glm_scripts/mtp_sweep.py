"""MTP drafts sweep: D = 0..4 on the fixed 4096-token prompt, greedy, 4k ctx.

    python mtp_sweep.py <exe> <tag> [d0] [d1]

Prints one JSON line per D with the engine's "MTP D drafts: A of O accepted" total and tg.
"""
import json
import os
import pathlib
import re
import subprocess
import sys

exe = sys.argv[1]
tag = sys.argv[2]
lo = int(sys.argv[3]) if len(sys.argv) > 3 else 0
hi = int(sys.argv[4]) if len(sys.argv) > 4 else 4
n = int(sys.argv[5]) if len(sys.argv) > 5 else 32
model = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
ids = pathlib.Path(r"E:/tmp/tokens4096.txt").read_text(encoding="utf-8").strip()
env = dict(os.environ)
env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
env.pop("STRATA_Q36_FA_LAYER", None)

for d in range(lo, hi + 1):
    out = pathlib.Path(rf"E:/tmp/mtp_{tag}_d{d}.log")
    with out.open("w", encoding="utf-8", errors="replace") as fh:
        rc = subprocess.call([exe, "--native", model, "--max-context", "8192", "--prefill", "2048",
                              "--mtp", str(d), "--draft-vocab", "8192", "--kv-type", "q4_0",
                              "--tokens", ids, "--n", str(n)],
                             cwd=str(pathlib.Path(exe).parent), env=env, stdout=fh, stderr=subprocess.STDOUT)
    text = out.read_text(encoding="utf-8", errors="replace")
    rec = {"tag": tag, "D": d, "rc": rc}
    m = re.search(r"MTP (\d+) drafts: (\d+) of (\d+) accepted", text)
    if m:
        rec.update(drafts=int(m.group(1)), accepted=int(m.group(2)), offered=int(m.group(3)),
                   alpha=round(int(m.group(2)) / max(1, int(m.group(3))), 4))
    m = re.search(r"(\d+) generated in ([\d.]+) ms \(([\d.]+) tok/s\)", text)
    if m:
        rec.update(gen_ms=float(m.group(2)), tg=float(m.group(3)))
    m = re.search(r"prompt (\d+) tokens in ([\d.]+) ms", text)
    if m:
        rec.update(prompt_tokens=int(m.group(1)), pp_ms=float(m.group(2)))
    m = re.search(r"^gen: ([0-9 ]+)$", text, re.M)
    if m:
        rec["gen"] = m.group(1).strip()
    print(json.dumps(rec, ensure_ascii=False))
