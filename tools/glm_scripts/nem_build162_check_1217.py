"""build162 (фикс combine, новый decode дефолтом): смоук-паритет с CPU-эталоном fwd2 + tg-замер 200k."""
import os, pathlib, subprocess, sys, time

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec")
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
BASE_ENV = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}

# 1) smoke: 5-token prompt + 12 greedy == CPU reference fwd2 (17 tokens)
sm = O / "smoke162.txt"
if sm.exists():
    sm.unlink()
with open(O / "smoke162.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids", "1784,8961,1307,5498,1395", "--max-new", "12",
                         "--tokens-out", str(sm), "--max-ctx", "8192"], stdout=f, stderr=subprocess.STDOUT,
                        env=BASE_ENV).returncode
ref = (D / "fwd2-tokens.txt").read_text().split()
got = sm.read_text().split() if sm.exists() else []
print("smoke rc", rc, "equal", got == ref, "got", " ".join(got), flush=True)

# 2) 200k tg: prompt204800 + 16 greedy tokens, --timing
t0 = time.time()
with open(O / "bench200k12.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(D / "prompt204800.txt"),
                         "--max-new", "16", "--timing", "--max-ctx", "245760"], stdout=f, stderr=subprocess.STDOUT,
                        env=BASE_ENV).returncode
print("bench200k rc", rc, "wall %.1f s" % (time.time() - t0), flush=True)
txt = (O / "bench200k12.log").read_text(errors="replace").splitlines()
for l in txt:
    if "prompt total" in l or "step" in l or "gpu stats" in l or "gpu:" in l or "slots" in l:
        print(l, flush=True)
print("ALLDONE", flush=True)
