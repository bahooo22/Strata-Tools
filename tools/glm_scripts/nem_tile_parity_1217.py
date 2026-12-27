"""Паритет тайлов: смоук 5+12 (== fwd2-эталон?) и логиты p46: 16x32 vs 4x32 на build165."""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec/tilepar")
O.mkdir(parents=True, exist_ok=True)
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
REF = (D / "fwd2-tokens.txt").read_text().split()
P46 = pathlib.Path(r"F:/tmp/nem_dec/split/p46.txt")


def run_smoke(tag, tile):
    e = {**BASE, **({"STRATA_NEMOTRON_FA_TILE": tile} if tile else {})}
    out = O / (tag + "_smoke.txt")
    if out.exists():
        out.unlink()
    with open(O / (tag + "_smoke.log"), "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", "1784,8961,1307,5498,1395",
                             "--max-new", "12", "--tokens-out", str(out), "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    got = out.read_text().split() if out.exists() else []
    print("smoke %-10s rc=%d equal_ref=%s got=%s" % (tag, rc, got == REF, " ".join(got[:17])), flush=True)


def run_logits(tag, tile):
    e = {**BASE, **({"STRATA_NEMOTRON_FA_TILE": tile} if tile else {})}
    with open(O / (tag + "_l.log"), "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(P46), "--max-new", "0",
                             "--logits-out", str(O / (tag + "_46.bin")), "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    print("logits %-10s rc=%d" % (tag, rc), flush=True)


def load(name):
    b = (O / name).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def cmp(a, b, la, lb):
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0
    for i in range(len(a)):
        d = a[i] - b[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; dot += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
    print("%-14s vs %-14s: maxabs %.4g meanabs %.4g cos %.9f" % (la, lb, mx, sm / len(a),
          dot / (math.sqrt(na * nb) + 1e-30)), flush=True)


run_smoke("t16x32_a", "16x32")
run_smoke("t16x32_b", "16x32")
run_smoke("t4x32_a", "4x32")
run_smoke("t4x32_b", "4x32")
run_smoke("t4x64", "4x64")
run_smoke("t2x32", "2x32")
run_logits("t16x32", "16x32")
run_logits("t16x32_b", "16x32")
run_logits("t4x32", "4x32")
run_logits("t4x64", "4x64")
run_logits("t2x32", "2x32")
cmp(load("t16x32_46.bin"), load("t16x32_b_46.bin"), "t16x32", "t16x32_b")
cmp(load("t16x32_46.bin"), load("t4x32_46.bin"), "t16x32", "t4x32")
cmp(load("t16x32_46.bin"), load("t4x64_46.bin"), "t16x32", "t4x64")
cmp(load("t16x32_46.bin"), load("t2x32_46.bin"), "t16x32", "t2x32")
print("ALLDONE", flush=True)
