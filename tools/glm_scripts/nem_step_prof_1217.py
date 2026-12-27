"""Профиль decode-шага на 200k (build162, новый decode по умолчанию): STEP_PROF + PROFILE по слоям."""
import os, pathlib, subprocess, sys, time

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
O = pathlib.Path(r"F:/tmp/nem_dec")
out_log = O / (sys.argv[1] if len(sys.argv) > 1 else "step200k13.log")
n = sys.argv[2] if len(sys.argv) > 2 else "16"
e = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", ""),
     "STRATA_NEMOTRON_STEP_PROF": "1", "STRATA_NEMOTRON_PROFILE": "1"}
t0 = time.time()
with open(out_log, "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(D / "prompt204800.txt"),
                         "--max-new", n, "--timing", "--max-ctx", "245760"], stdout=f, stderr=subprocess.STDOUT,
                        env=e).returncode
print("rc", rc, "wall %.1f s" % (time.time() - t0), flush=True)
txt = out_log.read_text(errors="replace").splitlines()
for l in txt:
    if any(k in l for k in ("step prof", "profile", "PROFILE", "gen[", "prompt total", "gpu stats", "gpu:")):
        print(l, flush=True)
print("ALLDONE", flush=True)
