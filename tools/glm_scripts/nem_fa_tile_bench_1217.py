"""Бенч FA-тайлов на 32k prefill (build163): STRATA_NEMOTRON_FA_TILE = 16x32 (база) | 8x32 | 8x64 | 4x32 | 16x16 | 12x64 | 8x16 | 4x16.

Меряет: prompt total (с), attn/mamba/moe из PROFILE=1 (3 первых батча 8192).
"""
import os, pathlib, re, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
O = pathlib.Path(r"F:/tmp/nem_dec")
VARIANTS = ["16x32", "4x32", "4x64", "2x32"]
res = []
for v in VARIANTS:
    e = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", ""),
         "STRATA_NEMOTRON_FA_TILE": v, "STRATA_NEMOTRON_PROFILE": "1"}
    log = O / f"fatile_{v}.log"
    with open(log, "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(D / "prompt32768.txt"),
                             "--max-new", "1", "--timing", "--max-ctx", "36864"], stdout=f, stderr=subprocess.STDOUT,
                            env=e).returncode
    t = log.read_text(errors="replace").replace("\r", "\n")
    m = re.search(r"prompt total: ([\d.]+)s \(32768 tokens, ([\d.]+) tok/s\)", t)
    att = [float(x) for x in re.findall(r"profile batch n=8192: mamba [\d.]+ ms \([^)]*\), attn ([\d.]+)", t)]
    prof = re.findall(r"profile batch n=\d+: mamba ([\d.]+) ms \(([\d.]+)/tok\), attn ([\d.]+) \(([\d.]+)/tok\), moe ([\d.]+) \(([\d.]+)/tok\)", t)
    line = f"{v:6s} rc={rc} total={m.group(1) if m else '?'}s pp={m.group(2) if m else '?'} attn={['%.0f' % a for a in att]}"
    print(line, flush=True)
    res.append((v, m.group(1) if m else "?", m.group(2) if m else "?", att))
print("ALLDONE", flush=True)
