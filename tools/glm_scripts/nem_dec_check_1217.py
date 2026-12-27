"""DEC_CHECK-серия 17.12: new split decode-attn vs старый путь на decode-шаге (step): 4 контрольных теста + float-вариант.

attn() исполняется только в per-token step (decode), поэтому промпт длины n-1 + --max-new 2 даёт один decode-шаг с n_pos=n.
"""
import os, pathlib, subprocess

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec")
D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron")
ids256 = (D / "prompt256.txt").read_text().split()
ids4096 = (D / "prompt4096.txt").read_text().split()
for n, src in [(46, ids256), (161, ids256), (3799, ids4096)]:
    (O / f"p{n}.txt").write_text(" ".join(src[:n]))
BASE_ENV = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}
RUNS = [
    ("s1_p47", "1", "p46.txt", {}),
    ("s76_p47", "76", "p46.txt", {}),
    ("s76_p162", "76", "p161.txt", {}),
    ("s76_p3800", "76", "p3799.txt", {}),
    ("s76_p162_float", "76", "p161.txt", {"STRATA_NEMOTRON_NO_FA_DEC": "1"}),
    ("s76_p3800_float", "76", "p3799.txt", {"STRATA_NEMOTRON_NO_FA_DEC": "1"}),
]
for name, split, prompt, extra in RUNS:
    e = {**BASE_ENV, **extra, "STRATA_NEMOTRON_NEW_DEC": "1", "STRATA_NEMOTRON_DEC_CHECK": "1",
         "STRATA_NEMOTRON_DEC_SPLIT": split}
    log = O / (name + ".log")
    with open(log, "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(O / prompt), "--max-new", "2",
                             "--max-ctx", "8192"], stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    print("==", name, "rc", rc, "prompt", prompt, flush=True)
    txt = log.read_text(errors="replace").splitlines()
    for l in [s for s in txt if "dec check" in s][-6:]:
        print(l, flush=True)
print("ALLDONE", flush=True)
