"""build175: этапы attention L42 — native (CPU/GPU со своими входами) и forced input (GPU на CPU-входе).

Этапы (NoPE: RoPE нет): xn -> q,k,v (проекции) -> [FA: QK/softmax/PV] -> pv (attnout до o-proj) -> attnout (o-proj).
Метрики: cos, maxabs, meanabs, E_rel = ||g-c||2/(||c||2+eps).
"""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
ROOT = pathlib.Path(r"F:/tmp/nem_dec/attn42")
CPU_D, GPU_D, GFX_D = ROOT / "cpu", ROOT / "gpu", ROOT / "gpu_forced"
for d in (CPU_D, GPU_D, GFX_D):
    d.mkdir(parents=True, exist_ok=True)
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5
L = 42
e = 2688

if not (CPU_D / ("cpu_p4_l%d_attn_xn.bin" % L)).exists():
    with open(ROOT / "cpu.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--prompt-ids", IDS, "--max-new", "0"], stdout=f, stderr=subprocess.STDOUT,
                            env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(CPU_D)}).returncode
    print("cpu rc", rc, flush=True)
    with open(ROOT / "gpu.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT, env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(GPU_D)}).returncode
    print("gpu rc", rc, flush=True)
    with open(ROOT / "gfx.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT,
                            env={**BASE, "STRATA_NEMOTRON_LAYERDUMP": str(GFX_D),
                                 "STRATA_NEMOTRON_ATTN_FORCE_X": str(CPU_D),
                                 "STRATA_NEMOTRON_ATTN_FORCE_LAYER": str(L)}).returncode
    print("gpu_forced rc", rc, flush=True)


def fl(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def met(c, g):
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0; d2 = 0.0
    for i in range(len(c)):
        d = g[i] - c[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; d2 += d * d; dot += c[i] * g[i]; na += c[i] * c[i]; nb += g[i] * g[i]
    return dot / (math.sqrt(na * nb) + 1e-30), mx, sm / len(c), math.sqrt(d2) / (math.sqrt(na) + 1e-30)


def cpu_s(nm):
    return fl(CPU_D / ("cpu_p%d_l%02d_%s.bin" % (NTOK - 1, L, nm)))


def gpu_s(d, nm):
    a = fl(d / ("gpu_l%02d_%s.bin" % (L, nm)))
    return a[(NTOK - 1) * len(a) // NTOK:]


STAGES = ["attn_xn", "attn_q", "attn_k", "attn_v", "attn_pv", "attnout"]
print("L42, pos4: этап | native GPU-CPU (cos/maxabs/meanabs/Erel) | forced-input GPU-CPU | forced vs native")
for nm in STAGES:
    c = cpu_s(nm)
    g = gpu_s(GPU_D, nm)
    gf = gpu_s(GFX_D, nm)
    if len(c) > len(g):
        c = c[:len(g)]   # CPU k_/v_ buffers are n_head*klen; only the first kv_dim entries are used
    mn = met(c, g); mf = met(c, gf); me = met(g, gf)
    print("%-9s len %5d | native cos %.7f maxabs %.4g meanabs %.4g Erel %.4g | forced cos %.7f maxabs %.4g meanabs %.4g Erel %.4g | f-vs-n maxabs %.4g"
          % (nm, len(c), mn[0], mn[1], mn[2], mn[3], mf[0], mf[1], mf[2], mf[3], me[1]), flush=True)
print("ALLDONE", flush=True)
