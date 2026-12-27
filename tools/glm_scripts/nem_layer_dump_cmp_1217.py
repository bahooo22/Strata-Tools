"""Послойная локализация GPU vs CPU (build169, LAYERDUMP): 5-токенный prefill, hidden после embed и каждого слоя.

CPU: cpu_p{pos}_{e|lNN}.bin (n_embd floats, per-token step); GPU: gpu_{e|lNN}.bin (n * n_embd, строки батча).
Сравнение: CPU p4 (последний токен) vs GPU строка 4; печать cos/maxabs/meanabs по слоям.
"""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
ROOT = pathlib.Path(r"F:/tmp/nem_dec/ldump")
CPU_D = ROOT / "cpu"
GPU_D = ROOT / "gpu"
for d in (ROOT, CPU_D, GPU_D):
    d.mkdir(parents=True, exist_ok=True)
for f in list(CPU_D.glob("*.bin")) + list(GPU_D.glob("*.bin")):
    f.unlink()
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5

with open(ROOT / "cpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--prompt-ids", IDS, "--max-new", "0"],
                        stdout=f, stderr=subprocess.STDOUT, env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(CPU_D)}).returncode
print("cpu rc", rc, flush=True)
with open(ROOT / "gpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                        stdout=f, stderr=subprocess.STDOUT, env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(GPU_D)}).returncode
print("gpu rc", rc, flush=True)


def load(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def cmp(a, b):
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0
    for i in range(len(a)):
        d = a[i] - b[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; dot += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
    return mx, sm / len(a), dot / (math.sqrt(na * nb) + 1e-30)


names = ["e"] + ["l%02d" % i for i in range(52)]
print("%-5s %10s %10s %12s" % ("layer", "cos", "maxabs", "meanabs"), flush=True)
first_bad = None
for nm in names:
    cp = CPU_D / ("cpu_p%d_%s.bin" % (NTOK - 1, nm))
    gp = GPU_D / ("gpu_%s.bin" % nm)
    if not cp.exists() or not gp.exists():
        print(nm, "MISSING", cp.exists(), gp.exists(), flush=True)
        continue
    c = load(cp)
    g = load(gp)
    e = len(c)
    g_row = g[(NTOK - 1) * e: NTOK * e]
    mx, ma, cos = cmp(c, g_row)
    flag = ""
    if first_bad is None and cos < 0.99999:
        first_bad = nm
        flag = " <-- первый cos<0.99999"
    print("%-5s %10.7f %10.4g %12.4g%s" % (nm, cos, mx, ma, flag), flush=True)
print("first_bad:", first_bad, flush=True)
print("ALLDONE", flush=True)
