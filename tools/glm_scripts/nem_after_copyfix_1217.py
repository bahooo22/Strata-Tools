"""После схемы copy_done_gen (build166): смоук vs fwd2 и логиты GPU vs CPU (cpu5/cpu6)."""
import math, os, pathlib, struct, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec/tilepar")
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
REF = (D / "fwd2-tokens.txt").read_text().split()


def run_smoke(tag, tile=None):
    e = {**BASE, **({"STRATA_NEMOTRON_FA_TILE": tile} if tile else {})}
    out = O / (tag + "_smoke.txt")
    if out.exists():
        out.unlink()
    with open(O / (tag + "_smoke.log"), "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", "1784,8961,1307,5498,1395",
                             "--max-new", "12", "--tokens-out", str(out), "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    got = out.read_text().split() if out.exists() else []
    print("smoke %-10s equal_ref=%s got=%s" % (tag, got == REF, " ".join(got[:17])), flush=True)


def load(p):
    b = pathlib.Path(p).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def cmp(a, b, la, lb):
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0
    for i in range(len(a)):
        d = a[i] - b[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; dot += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
    aa = max(range(len(a)), key=lambda i: a[i]); ab = max(range(len(b)), key=lambda i: b[i])
    print("%-14s vs %-14s: maxabs %.4g meanabs %.4g cos %.9f argmax %d/%d %s"
          % (la, lb, mx, sm / len(a), dot / (math.sqrt(na * nb) + 1e-30), aa, ab, "EQ" if aa == ab else "DIFF"), flush=True)


def run_gpu_logits(tag, tile=None):
    e = {**BASE, **({"STRATA_NEMOTRON_FA_TILE": tile} if tile else {}),
         "STRATA_NEMOTRON_LOGITS_STEP1": str(O / (tag + "_6.bin"))}
    with open(O / (tag + "_l.log"), "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", "1784,8961,1307,5498,1395",
                             "--max-new", "2", "--max-ctx", "8192", "--logits-out", str(O / (tag + "_5.bin"))],
                            stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    print("gpu logits %-10s rc=%d" % (tag, rc), flush=True)


run_smoke("b166_def")
run_smoke("b166_4x32", "4x32")
run_gpu_logits("b166_def")
run_gpu_logits("b166_4x32", "4x32")
c5 = load(O / "cpu5.bin"); c6 = load(O / "cpu6.bin")
for t in ("b166_def", "b166_4x32"):
    cmp(c5, load(O / (t + "_5.bin")), "cpu5", t + "_5")
    cmp(c6, load(O / (t + "_6.bin")), "cpu6", t + "_6")
print("ALLDONE", flush=True)
