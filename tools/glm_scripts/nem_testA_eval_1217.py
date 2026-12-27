"""Тест A (build171): GPU с принудительным CPU top-6 (слои 13,24,27) — послойный hidden vs CPU (ldump/cpu)."""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
ROOT = pathlib.Path(r"F:/tmp/nem_dec/ldump")
CPU_D = ROOT / "cpu"
GPU_D = ROOT / "gpu_forced"
GPU_D.mkdir(parents=True, exist_ok=True)
for f in GPU_D.glob("*.bin"):
    f.unlink()
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5
e = {**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(GPU_D),
     "STRATA_NEMOTRON_MOE_FORCE_DIR": r"F:/tmp/nem_dec/moedump/cpu",
     "STRATA_NEMOTRON_MOE_FORCE_LAYERS": "13,24,27"}
with open(ROOT / "gpu_forced.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                        stdout=f, stderr=subprocess.STDOUT, env=e).returncode
print("gpu forced rc", rc, "stderr:", (ROOT / "gpu_forced.log").read_text(errors="replace")[-300:].replace("\n", " | "), flush=True)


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
for nm in names:
    cp = CPU_D / ("cpu_p%d_%s.bin" % (NTOK - 1, nm))
    gp = GPU_D / ("gpu_%s.bin" % nm)
    if not cp.exists() or not gp.exists():
        print(nm, "MISSING", flush=True)
        continue
    c = load(cp); g = load(gp); e_ = len(c)
    g_row = g[(NTOK - 1) * e_: NTOK * e_]
    mx, ma, cos = cmp(c, g_row)
    mark = " *" if nm in ("l13", "l24", "l27") else ""
    print("%-5s %10.7f %10.4g %12.4g%s" % (nm, cos, mx, ma, mark), flush=True)
print("ALLDONE", flush=True)
