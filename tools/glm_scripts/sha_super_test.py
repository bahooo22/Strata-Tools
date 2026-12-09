"""SHA SUPER=1 vs SUPER=4 на промпте 4096 токенов (super включается при n > tmax).

Python subprocess передаёт командную строку до 32k символов (cmd-батник — только 8k),
поэтому 4096 id (26k символов) помещаются.

usage: sha_super_test.py <engine_exe> <out1.logits> <out4.logits>
"""
import json
import os
import random
import subprocess
import sys

MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"


def run(exe, ids, out, super_n):
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    if super_n:
        env["STRATA_Q36_SUPER_CHUNK"] = str(super_n)
    else:
        env.pop("STRATA_Q36_SUPER_CHUNK", None)
    cmd = [exe, "--native", MODEL, "--max-context", "4096", "--chunk", "128", "--batch", "1", "--no-graph",
           "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512", "--mtp", "0", "--kv-type", "q4_0",
           "--tokens", ",".join(map(str, ids)), "--n", "2", "--dump-full-logits", out]
    print("run:", "super", super_n or 1, "cmd", len(" ".join(cmd)))
    r = subprocess.run(cmd, cwd=os.path.dirname(exe), env=env, capture_output=True, text=True)
    print(r.stdout[-300:])
    print(r.stderr[-300:])
    return r.returncode


def main():
    exe = sys.argv[1]
    out1, out4 = sys.argv[2], sys.argv[3]
    mode = sys.argv[4] if len(sys.argv) > 4 else "1v4"
    random.seed(20261106)
    ids = [random.randrange(100, 200000) for _ in range(4096)]
    assert sum(len(str(i)) + 1 for i in ids) < 32000
    if mode == "4x2":   # same input twice at SUPER=4: separates a race from accumulated state
        rc1 = run(exe, ids, out1, 4)
        rc4 = run(exe, ids, out4, 4)
    else:
        rc1 = run(exe, ids, out1, 0)
        rc4 = run(exe, ids, out4, 4)
    print("rc1", rc1, "rc4", rc4)
    a = open(out1, "rb").read()
    b = open(out4, "rb").read()
    print("sizes", len(a), len(b), "BITEXACT" if a == b else "DIFF")
    return 0 if a == b else 1


if __name__ == "__main__":
    sys.exit(main())
