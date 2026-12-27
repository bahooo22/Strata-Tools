"""4-клеточный тест router GEMV (build172): вход CPU/GPU x вычисление CPU/GPU, слои 24,27, 5 токенов.

CPU/CPU — эталон matvec(gate, xn) (numpy); CPU/GPU — k_gate_f32_b на CPU-входе (GATE_FORCE_X);
GPU/CPU — numpy matvec на GPU-входе; GPU/GPU — родной GPU router.
"""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec/gate")
CPU_D, GPU_D, GFX_D = O / "cpu", O / "gpu", O / "gpu_forcex"
for d in (O, CPU_D, GPU_D, GFX_D):
    d.mkdir(parents=True, exist_ok=True)
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5
LAYERS = "24,27"
env_common = {**BASE, "STRATA_NEMOTRON_MOE_DUMP_LAYERS": LAYERS}

if not (CPU_D / "cpu_l24_gate.bin").exists():
    with open(O / "cpu.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--prompt-ids", IDS, "--max-new", "0"], stdout=f, stderr=subprocess.STDOUT,
                            env={**env_common, "STRATA_NEMOTRON_MOE_DUMP": str(CPU_D)}).returncode
    print("cpu rc", rc, flush=True)
if not (GPU_D / "gpu_l24_xn.bin").exists():
    with open(O / "gpu.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT,
                            env={**env_common, "STRATA_NEMOTRON_MOE_DUMP": str(GPU_D)}).returncode
    print("gpu rc", rc, flush=True)
if not (GFX_D / "gpu_l24_xn.bin").exists():
    with open(O / "gfx.log", "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT,
                            env={**env_common, "STRATA_NEMOTRON_MOE_DUMP": str(GFX_D),
                                 "STRATA_NEMOTRON_GATE_FORCE_X": str(CPU_D)}).returncode
    print("gpu_forcex rc", rc, flush=True)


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


e = 2688
for il in (24, 27):
    gate = fl(CPU_D / ("cpu_l%02d_gate.bin" % il))
    gn = len(gate) // e
    print("== layer %d (gate %dx%d)" % (il, gn, e), flush=True)
    for pos in range(NTOK):
        cxn = fl(CPU_D / ("cpu_l%02d_p%d_xn.bin" % (il, pos)))
        gx_all = fl(GPU_D / ("gpu_l%02d_xn.bin" % il))
        gxn = gx_all[pos * e:(pos + 1) * e]
        cr = fl(CPU_D / ("cpu_l%02d_p%d_router.bin" % (il, pos)))
        gr_all = fl(GPU_D / ("gpu_l%02d_router.bin" % il))
        gr = gr_all[pos * gn:(pos + 1) * gn]
        fx_all = fl(GFX_D / ("gpu_l%02d_router.bin" % il))
        fxr = fx_all[pos * gn:(pos + 1) * gn]
        # GPU input x CPU gate (numpy)
        try:
            import numpy as np
            W = np.array(gate, dtype=np.float32).reshape(gn, e)
            cg = (W @ np.array(gxn, dtype=np.float32)).tolist()
        except Exception:
            cg = [sum(gate[r * e + j] * gxn[j] for j in range(e)) for r in range(gn)]
        xcos, xmx, xma = met(cxn, gxn)
        r_cc = met(cr, cr)
        r_cg = met(cr, fxr)     # CPU вход -> GPU gate
        r_gc = met(cr, cg)      # GPU вход -> CPU gate
        r_gg = met(cr, gr)      # GPU вход -> GPU gate
        print("  pos%d xn: cos %.7f maxabs %.4g" % (pos, xcos, xmx), flush=True)
        print("    CPUin x CPUgate: cos %.7f maxabs %.4g (эталон)" % r_cc[:2], flush=True)
        print("    CPUin x GPUgate: cos %.7f maxabs %.4g meanabs %.4g" % r_cg, flush=True)
        print("    GPUin x CPUgate: cos %.7f maxabs %.4g meanabs %.4g" % r_gc, flush=True)
        print("    GPUin x GPUgate: cos %.7f maxabs %.4g meanabs %.4g" % r_gg, flush=True)
print("ALLDONE", flush=True)
