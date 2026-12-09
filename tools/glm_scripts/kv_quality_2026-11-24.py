"""kv_quality_2026-11-24.py — KV-кэш: качество форматов (Q6.7 плана).

Стенд: один и тот же промпт (ids из parity_prompts.ids) и одна и та же последовательность
force-токенов прогоняются движком несколько раз с разными --kv-type/--fdec; логиты
пишутся через --dump-full-logits, затем сравниваются с базой fp32: KL(база || тест),
top-1/top-5, и печатается компактная таблица.  Прогоны делает вызывающий (side-чат),
скрипт только считает; --run запускает их сам, по одному серверу за раз.

    python kv_quality_2026-11-24.py --selftest
    python kv_quality_2026-11-24.py --run --exe F:/tmp/.../strata-q36.exe --model D:/...gguf \
        --kv q8_0 --fdec 1 --out E:/.../glm/2026-11-23_session/kvq

Итог: <out>/summary.md и <out>/raw.json. Gate: top-1 100 % шагов базы, top-5 >= 92.5 %,
KL mean не хуже +10 % от базовой линии (база — fp32 и сама себя даёт KL 0).
"""
import argparse
import json
import pathlib
import subprocess
import sys

V = 248320

PROMPTS = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/tools/qwen35/parity_prompts.ids")
FORCE = "846,198,7734,264,2716,3255,883,264,324"   # девять валидных id токенов: сила форсинга


def log_softmax(a):
    import numpy as np
    m = a.max(axis=1, keepdims=True)
    e = np.exp(a - m)
    return a - m - np.log(e.sum(axis=1, keepdims=True))


def compare(base, test):
    import numpy as np
    P = log_softmax(np.fromfile(base, dtype=np.float32).reshape(-1, V))
    Q = log_softmax(np.fromfile(test, dtype=np.float32).reshape(-1, V))
    n = min(len(P), len(Q))
    P, Q = P[:n], Q[:n]
    kl = (np.exp(P) * (P - Q)).sum(axis=1)
    t1 = P.argmax(axis=1) == Q.argmax(axis=1)
    top5 = [(set(P[i].argsort()[-5:]) & set(Q[i].argsort()[-5:])) for i in range(n)]
    return {"steps": int(n), "kl_mean": float(kl.mean()), "kl_max": float(kl.max()),
            "top1": f"{int(t1.sum())}/{n}", "top5": f"{sum(len(x) for x in top5)}/{5 * n}"}


def run(exe, model, kv, fdec, dump, tokens, force, timeout=1800):
    cmd = [exe, "--model", model, "--tokens", tokens, "--n", "9", "--force", force,
           "--dump-full-logits", dump, "--max-context", "32768", "--kv-type", kv,
           "--fa", "-2", "--fa-tile", "4", "--super-chunk", "8", "--mtp", "0", "--prefill", "2048"]
    if fdec:
        cmd += ["--fdec", "1"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stderr or "")[-400:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--exe", default=r"F:/tmp/sync0218-build-strata/strata-q36.exe")
    ap.add_argument("--model", default="")
    ap.add_argument("--out", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/kvq")
    ap.add_argument("--kv", default="q8_0")
    ap.add_argument("--fdec", type=int, default=1)
    ap.add_argument("--line", type=int, default=0)
    a = ap.parse_args()
    if a.selftest:
        import numpy as np
        b = pathlib.Path(a.out) / "self-base.bin"
        t = pathlib.Path(a.out) / "self-test.bin"
        b.parent.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(1)
        base = rng.normal(size=(3, V)).astype(np.float32)
        base.tofile(b)
        np.array(base, dtype=np.float32).tofile(t)
        r = compare(b, t)
        assert r["top1"] == "3/3" and r["top5"] == "15/15" and r["kl_mean"] < 1e-6, r
        print("selftest OK", r)
        return 0
    if not a.run:
        print("укажите --run (или --selftest)"); return 1
    if not a.model:
        print("--model required"); return 1
    lines = PROMPTS.read_text(encoding="utf-8").splitlines()
    tokens = lines[a.line % len(lines)].strip()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    base_bin, test_bin = out / "base.bin", out / f"test-{a.kv}-fdec{a.fdec}.bin"
    rows = {}
    for name, kv, fdec, dst in (("base_fp32", "fp32", 0, base_bin), (f"kv={a.kv} fdec={a.fdec}", a.kv, a.fdec, test_bin)):
        rc, tail = run(a.exe, a.model, kv, fdec, str(dst), tokens, FORCE)
        print(f"{name}: rc={rc} {tail[:160]}", flush=True)
        if rc != 0:
            return 2
    rows["base_self"] = compare(base_bin, base_bin)
    rows[f"{a.kv}_fdec{a.fdec}"] = compare(base_bin, test_bin)
    md = ["# KV-качество", "", "| вариант | шагов | KL mean | KL max | top-1 | top-5 |", "|---|---:|---:|---:|---|---|"]
    for k, r in rows.items():
        md.append(f"| {k} | {r['steps']} | {r['kl_mean']:.5f} | {r['kl_max']:.5f} | {r['top1']} | {r['top5']} |")
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "raw.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
