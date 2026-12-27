"""Тесты эквивалентности prefill (build164): цельный step_many(46) vs разрез 32+14 (со snapshot и без) + повторяемость.

STRATA_NEMOTRON_SPLIT_AT=32 [+ SPLIT_NOSNAP=1], LOGITS_MID (после 32), LOGITS_STEP1 (после 1-го decode-шага).
Сравнение: maxabs, meanabs, cos, argmax.
"""
import math, os, pathlib, struct, subprocess, sys

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
O = pathlib.Path(r"F:/tmp/nem_dec/split")
O.mkdir(parents=True, exist_ok=True)
PROMPT = O / "p46.txt"
ids = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/prompt256.txt").read_text().split()
PROMPT.write_text(" ".join(ids[:46]))
BASE = {**os.environ, "PATH": r"F:/CUDA/cuda-13.3/bin" + os.pathsep + os.environ.get("PATH", "")}


def run(tag, extra_env):
    e = {**BASE, **extra_env}
    log = O / (tag + ".log")
    with open(log, "wb") as f:
        rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(PROMPT), "--max-new", "2",
                             "--logits-out", str(O / (tag + "_46.bin")), "--max-ctx", "8192"],
                            stdout=f, stderr=subprocess.STDOUT, env=e).returncode
    print("run", tag, "rc", rc, flush=True)
    return rc


def load(name):
    b = (O / name).read_bytes()
    return list(struct.unpack("<%df" % (len(b) // 4), b))


def cmp(a, b, la, lb):
    n = min(len(a), len(b))
    mx = 0.0; sm = 0.0; dot = 0.0; na = 0.0; nb = 0.0
    arg_a = max(range(len(a)), key=lambda i: a[i]); arg_b = max(range(len(b)), key=lambda i: b[i])
    for i in range(n):
        d = a[i] - b[i]; ad = abs(d)
        if ad > mx: mx = ad
        sm += ad; dot += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i]
    cos = dot / (math.sqrt(na * nb) + 1e-30)
    print("%-26s vs %-26s: maxabs %.4g meanabs %.4g cos %.9f argmax %d/%d %s"
          % (la, lb, mx, sm / n, cos, arg_a, arg_b, "EQ" if arg_a == arg_b else "DIFF"), flush=True)


# 1) full (несколько повторов)
run("full_a", {"STRATA_NEMOTRON_LOGITS_STEP1": str(O / "full_a_step1.bin")})
run("full_b", {"STRATA_NEMOTRON_LOGITS_STEP1": str(O / "full_b_step1.bin")})
run("full_c", {"STRATA_NEMOTRON_LOGITS_STEP1": str(O / "full_c_step1.bin")})
# 2) split 32+14 со snapshot
run("split_snap", {"STRATA_NEMOTRON_SPLIT_AT": "32", "STRATA_NEMOTRON_LOGITS_MID": str(O / "split_snap_mid32.bin"),
                   "STRATA_NEMOTRON_LOGITS_STEP1": str(O / "split_snap_step1.bin")})
run("split_snap_b", {"STRATA_NEMOTRON_SPLIT_AT": "32", "STRATA_NEMOTRON_LOGITS_MID": str(O / "split_snap_b_mid32.bin"),
                     "STRATA_NEMOTRON_LOGITS_STEP1": str(O / "split_snap_b_step1.bin")})
# 3) split 32+14 без snapshot
run("split_nosnap", {"STRATA_NEMOTRON_SPLIT_AT": "32", "STRATA_NEMOTRON_SPLIT_NOSNAP": "1",
                     "STRATA_NEMOTRON_LOGITS_MID": str(O / "split_nosnap_mid32.bin"),
                     "STRATA_NEMOTRON_LOGITS_STEP1": str(O / "split_nosnap_step1.bin")})

# 4) отдельный прогон промпта из первых 32 токенов = «состояние после 32»
P32 = O / "p32.txt"
P32.write_text(" ".join(ids[:32]))
with open(O / "full32.log", "wb") as f:
    rc = subprocess.run([EXE, "--model", GGUF, "--cuda", "--prompt-ids-file", str(P32), "--max-new", "0",
                         "--logits-out", str(O / "full32_32.bin"), "--max-ctx", "8192"],
                        stdout=f, stderr=subprocess.STDOUT, env=BASE).returncode
print("run full32 rc", rc, flush=True)

L = {k: load(k + ".bin") for k in ["full_a_46", "full_b_46", "full_c_46", "split_snap_46", "split_snap_b_46",
                                    "split_nosnap_46", "split_snap_mid32", "split_snap_b_mid32", "split_nosnap_mid32",
                                    "full32_32",
                                    "full_a_step1", "full_b_step1", "full_c_step1", "split_snap_step1",
                                    "split_snap_b_step1", "split_nosnap_step1"]}
print("== детерминизм (повторы)")
cmp(L["full_a_46"], L["full_b_46"], "full_a_46", "full_b_46")
cmp(L["full_a_46"], L["full_c_46"], "full_a_46", "full_c_46")
cmp(L["full_a_step1"], L["full_b_step1"], "full_a_step1", "full_b_step1")
cmp(L["split_snap_46"], L["split_snap_b_46"], "split_snap_46", "split_snap_b_46")
cmp(L["split_snap_mid32"], L["split_snap_b_mid32"], "split_snap_mid32", "split_snap_b_mid32")
print("== после 46: full vs split")
cmp(L["full_a_46"], L["split_snap_46"], "full_a_46", "split_snap_46")
cmp(L["full_a_46"], L["split_nosnap_46"], "full_a_46", "split_nosnap_46")
cmp(L["split_snap_46"], L["split_nosnap_46"], "split_snap_46", "split_nosnap_46")
print("== mid32: snap vs nosnap")
cmp(L["split_snap_mid32"], L["split_nosnap_mid32"], "split_snap_mid32", "split_nosnap_mid32")
print("== mid32 vs отдельный full32")
cmp(L["full32_32"], L["split_snap_mid32"], "full32_32", "split_snap_mid32")
cmp(L["full32_32"], L["split_nosnap_mid32"], "full32_32", "split_nosnap_mid32")
print("== первый decode (после 1 шага)")
cmp(L["full_a_step1"], L["split_snap_step1"], "full_a_step1", "split_snap_step1")
cmp(L["full_a_step1"], L["split_nosnap_step1"], "full_a_step1", "split_nosnap_step1")
cmp(L["split_snap_step1"], L["split_nosnap_step1"], "split_snap_step1", "split_nosnap_step1")
print("ALLDONE", flush=True)
