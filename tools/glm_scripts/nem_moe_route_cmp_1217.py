"""Сравнение маршрутизации MoE CPU vs GPU (build170, STRATA_NEMOTRON_MOE_DUMP) на 5-токенном prefill.

Кладёт пакет layer24/ и layer27/ (router_logits, probs, top6_indices, top6_weights, top7_scores — cpu/gpu),
печатает router cos/maxabs, совпадение top-6, веса и Delta6 = score(6) - score(7).
"""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
ROOT = pathlib.Path(r"F:/tmp/nem_dec/moedump")
CPU_D = ROOT / "cpu"
GPU_D = ROOT / "gpu"
for d in (ROOT, CPU_D, GPU_D):
    d.mkdir(parents=True, exist_ok=True)
for f in list(CPU_D.glob("*.bin")) + list(GPU_D.glob("*.bin")):
    f.unlink()
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
IDS = "1784,8961,1307,5498,1395"
NTOK = 5
LAYERS = "13,24,27"

with open(ROOT / "cpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--prompt-ids", IDS, "--max-new", "0"],
                        stdout=f, stderr=subprocess.STDOUT,
                        env={**BASE, "STRATA_NEMOTRON_MOE_DUMP": str(CPU_D),
                             "STRATA_NEMOTRON_MOE_DUMP_LAYERS": LAYERS}).returncode
print("cpu rc", rc, flush=True)
with open(ROOT / "gpu.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", IDS, "--max-new", "0", "--max-ctx", "8192"],
                        stdout=f, stderr=subprocess.STDOUT,
                        env={**BASE, "STRATA_NEMOTRON_MOE_DUMP": str(GPU_D),
                             "STRATA_NEMOTRON_MOE_DUMP_LAYERS": LAYERS}).returncode
print("gpu rc", rc, flush=True)


def fl(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def it(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%di" % (len(b) // 4), b))


def wf(p, v):
    pathlib.Path(p).write_bytes(struct.pack("<%df" % len(v), *v))


def wi(p, v):
    pathlib.Path(p).write_bytes(struct.pack("<%di" % len(v), *v))


def sig(x):
    return 1.0 / (1.0 + math.exp(-x))


for il in [int(x) for x in LAYERS.split(",")]:
    print("== layer %d" % il, flush=True)
    bias = fl(CPU_D / ("cpu_l%02d_p%d_bias.bin" % (il, NTOK - 1)))
    narr = len(bias)
    pdir = ROOT / ("layer%d" % il)
    pdir.mkdir(exist_ok=True)
    gr_all = fl(GPU_D / ("gpu_l%02d_router.bin" % il))
    gi_all = it(GPU_D / ("gpu_l%02d_idx.bin" % il))
    gw_all = fl(GPU_D / ("gpu_l%02d_w.bin" % il))
    used = len(gi_all) // NTOK
    for pos in range(NTOK):
        cr = fl(CPU_D / ("cpu_l%02d_p%d_router.bin" % (il, pos)))
        ci = it(CPU_D / ("cpu_l%02d_p%d_idx.bin" % (il, pos)))
        cw = fl(CPU_D / ("cpu_l%02d_p%d_w.bin" % (il, pos)))
        gr = gr_all[pos * narr:(pos + 1) * narr]
        gi = gi_all[pos * used:(pos + 1) * used]
        gw = gw_all[pos * used:(pos + 1) * used]
        mx = max(abs(cr[i] - gr[i]) for i in range(narr))
        dot = sum(cr[i] * gr[i] for i in range(narr))
        na = math.sqrt(sum(x * x for x in cr)); nb = math.sqrt(sum(x * x for x in gr))
        cos = dot / (na * nb + 1e-30)
        cprobs = [sig(x) for x in cr]; gprobs = [sig(x) for x in gr]
        csel = [cprobs[i] + bias[i] for i in range(narr)]; gsel = [gprobs[i] + bias[i] for i in range(narr)]
        ct = sorted(range(narr), key=lambda i: -csel[i])[:used + 1]
        gt = sorted(range(narr), key=lambda i: -gsel[i])[:used + 1]
        same = ci == gi
        d6c = csel[ct[used - 1]] - csel[ct[used]]
        d6g = gsel[gt[used - 1]] - gsel[gt[used]]
        print("  pos%d router cos %.7f maxabs %.4g | top6 %s | Delta6 cpu %.4g gpu %.4g | struct_top7 cpu %s gpu %s"
              % (pos, cos, mx, "SAME" if same else "DIFF", d6c, d6g, ct, gt), flush=True)
        if pos == NTOK - 1:
            wf(pdir / "cpu_router_logits.bin", cr); wf(pdir / "gpu_router_logits.bin", gr)
            wf(pdir / "cpu_probs.bin", cprobs); wf(pdir / "gpu_probs.bin", gprobs)
            wi(pdir / "cpu_top6_indices.bin", ci); wi(pdir / "gpu_top6_indices.bin", gi)
            wf(pdir / "cpu_top6_weights.bin", cw); wf(pdir / "gpu_top6_weights.bin", gw)
            wf(pdir / "cpu_top7_scores.bin", [csel[i] for i in ct]); wf(pdir / "gpu_top7_scores.bin", [gsel[i] for i in gt])
            wf(pdir / "bias.bin", bias)
            print("    top6 cpu idx %s" % ci, flush=True)
            print("    top6 gpu idx %s" % gi, flush=True)
            print("    top6 cpu w %s" % ["%.4f" % x for x in cw], flush=True)
            print("    top6 gpu w %s" % ["%.4f" % x for x in gw], flush=True)
print("ALLDONE", flush=True)
