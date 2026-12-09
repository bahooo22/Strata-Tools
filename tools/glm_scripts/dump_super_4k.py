"""Дамп состояния super-промпта для задачи #202: N=1 против N=4, T=4600 (не кратно 2048).

Запускает build-super-dump/strata-q36.exe CLI-путём (как gen_compare.py run): одинаковые ids,
--max-context 8192, --n 2, --mtp 0, --no-graph, kv q4_0; env STRATA_Q36_SUPER_CHUNK и
STRATA_Q36_DUMP_STATE. Затем compare_state_dump.py сравнивает файлы.
"""
import os
import random
import subprocess
import sys

EXE = r"C:\Projects\Strata-3060Ti\engine-super-dump\build-super-dump\strata-q36.exe"
MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
TOKENS = 4600
N = 2
SEED = 1234

rng = random.Random(SEED)
ids = [rng.randrange(100, 200000) for _ in range(TOKENS)]
tok_arg = ",".join(map(str, ids))
assert len(tok_arg) < 31000, len(tok_arg)

base = [EXE, "--native", MODEL, "--max-context", "8192", "--chunk", "128", "--batch", "1",
        "--no-graph", "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512",
        "--mtp", "0", "--kv-type", "q4_0", "--tokens", tok_arg, "--n", str(N),
        "--dump-full-logits"]

for n_super, dump in ((1, r"E:\tmp\s1.bin"), (4, r"E:\tmp\s4.bin")):
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    env["STRATA_Q36_SUPER_CHUNK"] = str(n_super)
    env["STRATA_Q36_DUMP_STATE"] = dump
    out = dump.replace(".bin", ".logits")
    cmd = base + [out]
    r = subprocess.run(cmd, cwd=os.path.dirname(EXE), env=env, capture_output=True, text=True, timeout=3600)
    print("super=%d rc=%d dump=%s logits=%s" % (n_super, r.returncode, dump, out), flush=True)
    if r.returncode != 0:
        print(r.stdout[-600:])
        print(r.stderr[-600:])
        sys.exit(r.returncode)
print("done")
