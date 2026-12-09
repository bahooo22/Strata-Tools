"""SHA-гейт MTP 0 против MTP 2 на 4096 токенах (issue #31472: spec draft и temp-0).

Один и тот же вход, greedy, --dump-full-logits. Сначала контроль (0 vs 0) доказывает
воспроизводимость, затем 0 против 2. Бит-в-бит => спец-драфт не меняет выход при temp=0.

usage: sha_mtp_0_vs_2.py <engine_exe> <workdir> [control|0v2 ...]
"""
import os
import random
import subprocess
import sys

MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"


def run(exe, ids, out, mtp, workdir):
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    cmd = [exe, "--native", MODEL, "--max-context", "4096", "--chunk", "128", "--batch", "1", "--no-graph",
           "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512", "--mtp", str(mtp),
           "--kv-type", "q4_0", "--tokens", ",".join(map(str, ids)), "--n", "2", "--dump-full-logits", out]
    print(f"run: mtp={mtp} out={out} cmd_len={len(' '.join(cmd))}")
    r = subprocess.run(cmd, cwd=os.path.dirname(exe), env=env, capture_output=True, text=True)
    print(r.stdout[-200:].strip())
    print(r.stderr[-200:].strip())
    return r.returncode


def main():
    exe, workdir = sys.argv[1], sys.argv[2]
    mode = sys.argv[3] if len(sys.argv) > 3 else "0v2"
    random.seed(20261109)
    ids = [random.randrange(100, 200000) for _ in range(4096)]
    assert sum(len(str(i)) + 1 for i in ids) < 32000
    a = os.path.join(workdir, f"mtp-a-{mode}.logits")
    b = os.path.join(workdir, f"mtp-b-{mode}.logits")
    if mode == "control":
        rc1, rc2 = run(exe, ids, a, 0, workdir), run(exe, ids, b, 0, workdir)
        label = "0 vs 0 (control)"
    else:
        rc1, rc2 = run(exe, ids, a, 0, workdir), run(exe, ids, b, 2, workdir)
        label = "0 vs 2"
    print(f"rc_a={rc1} rc_b={rc2} [{label}]")
    da, db = open(a, "rb").read(), open(b, "rb").read()
    print(f"sizes {len(da)} {len(db)}", "BITEXACT" if da == db else "DIFF")
    if da != db and len(da) == len(db):
        import struct
        fa = struct.unpack(f"<{len(da) // 4}f", da)
        fb = struct.unpack(f"<{len(db) // 4}f", db)
        diffs = [(i, x, y) for i, (x, y) in enumerate(zip(fa, fb)) if x != y]
        print(f"float_diffs={len(diffs)} max_abs={max(abs(x - y) for _, x, y in diffs):.6g}")
        for row in diffs[:5]:
            print("  idx=%d a=%.6g b=%.6g" % row)


if __name__ == "__main__":
    main()
