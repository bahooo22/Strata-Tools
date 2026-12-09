"""G7: accept-rate MTP на 4k, base (RG=16) против test (RG=8).

    python mtp_accept.py --exe-base <build-gdn-base.exe> --exe-test <build-gdn-rg8.exe> --n 64 \
        --out E:\\tmp\\mtp -- [--env-a K=V] [--env-b K=V]
    python mtp_accept.py --selftest

Снимает тот же CLI-путь, что и остальные гейты (--tokens 4096 --n 64 --mtp 2, greedy), и читает
СУЩЕСТВУЮЩИЕ строки движка, ничего не патча:
  stderr: "strata-q36: ... MTP %d drafts: %lld of %lld accepted (%.0f%%)"      (q36_engine.cu:4567-4570)
  stdout: "DONE %lld %zu %.1f %.1f %s %lld %lld %zu ..."                      (accepted = поле 6, offered = 7)
  stdout: "gen: <id> <id> ..."                                               (сгенерированные токены)
Порог: |Δaccepted| не больше одного окна, то есть mtp_d (2) на весь прогон; при 64 токенах это
128 offered, значит 2 accepted = 1.6 п.п. Токены сравниваются шаг за шагом отдельно — это качество,
accept-rate — это поведение драфтера.
"""
from __future__ import annotations

import argparse
import os
import random
import re
import subprocess
import sys

MODEL = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
RE_MTP = re.compile(r"MTP (\d+) drafts: (\d+) of (\d+) accepted \((\d+)%\)")
RE_DONE = re.compile(r"^DONE (\d+) (\d+) (\S+) (\S+) (\S+) (\d+) (\d+) (\d+)", re.M)
RE_GEN = re.compile(r"^gen:((?: \d+)+)", re.M)


def run(exe, ids, out, n, mtp, env_pairs):
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    for kv in env_pairs:
        k, _, v = kv.partition("=")
        env[k] = v
    cmd = [exe, "--native", MODEL, "--max-context", "4096", "--chunk", "128", "--batch", "1", "--no-graph",
           "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512", "--mtp", str(mtp),
           "--kv-type", "q4_0", "--tokens", ",".join(map(str, ids)), "--n", str(n), "--dump-full-logits", out]
    r = subprocess.run(cmd, cwd=os.path.dirname(exe), env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=7200)
    return r.returncode, r.stdout, r.stderr


def parse(stdout, stderr):
    m = RE_MTP.search(stderr)
    done = RE_DONE.search(stdout)
    gen = RE_GEN.search(stdout)
    if not gen:
        # --dump-full-logits writes the ids only in the file; the text form may be absent
        gen_ids = []
    else:
        gen_ids = [int(x) for x in gen.group(1).split()]
    if m:
        return {"mtp": int(m.group(1)), "accepted": int(m.group(2)), "offered": int(m.group(3)),
                "rate": float(m.group(4)), "gen": gen_ids, "src": "stderr"}
    if done:
        return {"mtp": None, "accepted": int(done.group(6)), "offered": int(done.group(7)), "rate": None,
                "gen": gen_ids, "src": "DONE"}
    return None


def compare(a, b, mtp):
    if a is None or b is None:
        print("не разобрал строки: base=%s test=%s" % (a is not None, b is not None))
        return 2
    da = b["accepted"] - a["accepted"]
    print("base: accepted %d of %d%s" % (a["accepted"], a["offered"],
                                         "" if a["rate"] is None else " (%.0f%%)" % a["rate"]))
    print("test: accepted %d of %d%s" % (b["accepted"], b["offered"],
                                         "" if b["rate"] is None else " (%.0f%%)" % b["rate"]))
    print("Δaccepted = %+d, порог |Δ| <= %d (одно окно при mtp=%d)" % (da, mtp, mtp))
    n = min(len(a["gen"]), len(b["gen"]))
    bad = sum(1 for i in range(n) if a["gen"][i] != b["gen"][i])
    if n:
        print("токенов: %d и %d, расхождений на общих %d: %d" % (len(a["gen"]), len(b["gen"]), n, bad))
    else:
        print("токенов: gen: в stdout нет (смотри файл логитов)")
    ok = abs(da) <= mtp
    print("ИТОГ: %s" % ("accept-rate в норме" if ok else "ПРОСАДКА больше одного окна"))
    return 0 if ok else 1


def selftest():
    st = ("strata-q36: prompt 4096 tokens in 1000.0 ms, 64 generated in 500.0 ms (128.0 tok/s), "
          "MTP 2 drafts: 40 of 128 accepted (31%)\n")
    p = parse("", st)
    if not p or p["accepted"] != 40 or p["offered"] != 128 or p["mtp"] != 2:
        print("ОТКАЗ: не разобрал MTP-строку: %r" % (p,))
        return 1
    so = ("DONE 64 4096 1000.0 500.0 stop 40 128 1000 0 0 0 0 0.0 5 0\n"
          "gen: 11 12 13\n")
    q = parse(so, "")
    if not q or q["accepted"] != 40 or q["offered"] != 128 or q["gen"] != [11, 12, 13]:
        print("ОТКАЗ: не разобрал DONE/gen: %r" % (q,))
        return 1
    a = {"accepted": 40, "offered": 128, "rate": 31.0, "gen": [1, 2, 3]}
    b = {"accepted": 41, "offered": 128, "rate": 32.0, "gen": [1, 2, 3]}
    if compare(a, b, 2) != 0:
        print("ОТКАЗ: +1 accepted при пороге 2 признан просадкой")
        return 1
    b2 = {"accepted": 37, "offered": 128, "rate": 29.0, "gen": [1, 2, 3]}
    if compare(a, b2, 2) != 1:
        print("ОТКАЗ: -3 accepted при пороге 2 не поймано")
        return 1
    print("selftest ок: обе строки разобраны, допуск 2 пропущен, -3 отбит")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe-base")
    ap.add_argument("--exe-test")
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--tokens", type=int, default=4096)
    ap.add_argument("--seed", type=int, default=20261106)
    ap.add_argument("--mtp", type=int, default=2)
    ap.add_argument("--env-a", action="append", default=[])
    ap.add_argument("--env-b", action="append", default=[])
    ap.add_argument("--out", default=r"E:\tmp\mtp")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.exe_base or not a.exe_test:
        ap.error("нужны --exe-base и --exe-test")
    rng = random.Random(a.seed)
    ids = [rng.randrange(100, 200000) for _ in range(a.tokens)]
    assert sum(len(str(i)) + 1 for i in ids) < 32000
    rc1, so1, se1 = run(a.exe_base, ids, a.out + "-base.logits", a.n, a.mtp, a.env_a)
    rc2, so2, se2 = run(a.exe_test, ids, a.out + "-test.logits", a.n, a.mtp, a.env_b)
    if rc1 or rc2:
        print("rc base %d, test %d" % (rc1, rc2))
        print((se1 + se2)[-600:])
        return 2
    return compare(parse(so1, se1), parse(so2, se2), a.mtp)


if __name__ == "__main__":
    sys.exit(main())
