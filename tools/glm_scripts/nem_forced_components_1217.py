"""build173: CPU/GPU при принудительно одинаковых CPU top-6 на ВСЕХ MoE-слоях — компоненты по слоям.

Сравнивает (pos 4): hidden после слоёв, attnout (attn-слои), shared и moeout (moe-слои), routed.
"""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
ROOT = pathlib.Path(r"F:/tmp/nem_dec/forced_all")
CPU_D, GPU_D = ROOT / "cpu", ROOT / "gpu"
for d in (CPU_D, GPU_D):
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.bin"):
        f.unlink()
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5
e = 2688

with open(ROOT / "cpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--prompt-ids", IDS, "--max-new", "0"], stdout=f, stderr=subprocess.STDOUT,
                        env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(CPU_D), "STRATA_NEMOTRON_MOE_DUMP": str(CPU_D)}).returncode
print("cpu rc", rc, flush=True)
with open(ROOT / "gpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                        stdout=f, stderr=subprocess.STDOUT,
                        env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(GPU_D),
                             "STRATA_NEMOTRON_MOE_FORCE_DIR": str(CPU_D)}).returncode
print("gpu forced-all rc", rc, flush=True)


def fl(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def met(a, b):
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0
    for i in range(len(a)):
        d = a[i] - b[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; dot += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
    return dot / (math.sqrt(na * nb) + 1e-30), mx, sm / len(a)


def cpu_v(nm):
    return fl(CPU_D / ("cpu_p%d_%s.bin" % (NTOK - 1, nm)))


def gpu_row(nm):
    g = fl(GPU_D / ("gpu_%s.bin" % nm))
    return g[(NTOK - 1) * e: NTOK * e]


MOE = [1, 3, 6, 8, 10, 13, 15, 17, 20, 22, 24, 27, 29, 31, 34, 36, 38, 40, 43, 45, 47, 49, 51]
ATTN = [5, 12, 19, 26, 33, 42]
print("== hidden по слоям (forced CPU top-6 на всех MoE)")
prev = 0.0
for il in range(52):
    nm = "l%02d" % il
    try:
        c = cpu_v(nm); g = gpu_row(nm)
    except Exception:
        print(nm, "MISSING", flush=True); continue
    cos, mx, ma = met(c, g)
    kind = "attn" if il in ATTN else ("moe" if il in MOE else "mamba")
    print("%-5s %-5s cos %.7f maxabs %.4g meanabs %.4g  d=%.4g" % (nm, kind, cos, mx, ma, ma - prev), flush=True)
    prev = ma
print("== компоненты (pos 4)")
for il in ATTN:
    try:
        c = cpu_v("l%02d_attnout" % il); g = gpu_row("l%02d_attnout" % il)
    except Exception:
        print("attnout l%02d MISSING" % il, flush=True); continue
    cos, mx, ma = met(c, g)
    print("attnout l%02d cos %.7f maxabs %.4g meanabs %.4g" % (il, cos, mx, ma), flush=True)
for il in MOE:
    nm = "l%02d" % il
    hin = gpu_row("e" if il == 0 else ("l%02d" % (il - 1)))
    cs = cpu_v(nm + "_shared"); gs = gpu_row(nm + "_shared")
    cm = cpu_v(nm + "_moeout"); gx1 = gpu_row(nm + "_moexb1")
    gm = [gx1[i] + gs[i] - hin[i] for i in range(e)]
    gr = [gx1[i] - hin[i] for i in range(e)]
    cr = [cm[i] - cs[i] for i in range(e)]
    cs_ = met(cs, gs); cm_ = met(cm, gm); cr_ = met(cr, gr)
    print("moe l%02d: shared cos %.7f maxabs %.4g meanabs %.4g | routed cos %.7f maxabs %.4g meanabs %.4g | moeout cos %.7f maxabs %.4g meanabs %.4g"
          % (il, cs_[0], cs_[1], cs_[2], cr_[0], cr_[1], cr_[2], cm_[0], cm_[1], cm_[2]), flush=True)
print("ALLDONE", flush=True)
