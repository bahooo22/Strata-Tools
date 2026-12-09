"""Сравнение длинной генерации двух прогонов q36: шаг -> аргмакс, расхождения, max_abs логитов.

    # 1) два уже снятых --dump-full-logits (float32, шаги x V; так пишет tools/qwen35/kl.py)
    python gen_compare.py run --exe <base.exe> --out a.logits [--n 2 --tokens 4096 --env K=V]
    python gen_compare.py logits a.logits b.logits [--vocab 248320]

    # 2) снять заново через live-харнес (96k промпт: --tokens inline не влез бы в 32k командной строки)
    python gen_compare.py serve --cfg strata-kat-iq4xs-96k-super-fa --tokens 78000 --gen 64 \
        --env-a STRATA_Q36_SUPER_CHUNK=1 --env-b STRATA_Q36_SUPER_CHUNK=4 --out E:/tmp/gen-cmp.jsonl
    # контроль «база против базы»: то же самое, но один и тот же env с двух сторон
    python gen_compare.py serve --cfg ... --env-a STRATA_Q36_SUPER_CHUNK=1 --env-b STRATA_Q36_SUPER_CHUNK=1
    # две РАЗНЫЕ сборки (например, kGdnRowGroups 16 и 8): конфиги с разными exe
    python gen_compare.py serve --cfg-a strata-kat-iq4xs-96k-super --cfg-b strata-kat-iq4xs-96k-super-gdn ...

    python gen_compare.py --selftest

Логиты (-dump-full-logits) дают настоящий max_abs по всему словарю. Через сервер доступны
log-вероятности выбранного токена и top-k (`bytes` + `logprob`, поля OpenAI-совместимого ответа
serve/server.py:6766-6778): этого хватает, чтобы поймать расхождение шага и оценить его размер в
лог-вероятностях, но это не сырые логиты — в отчёте так и писать.
"""
from __future__ import annotations

import argparse
import array
import json
import os
import pathlib
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
V_DEFAULT = 248320     # KAT-Coder-V2.5: словарь плана; переопределяется --vocab


def read_logits(path, vocab):
    a = array.array("f")
    with open(path, "rb") as f:
        a.fromfile(f, os.path.getsize(path) // 4)
    if len(a) % vocab:
        raise SystemExit("%s: %d float не делится на словарь %d" % (path, len(a), vocab))
    return [a[i:i + vocab] for i in range(0, len(a), vocab)]


def argmax(row):
    best, bi = row[0], 0
    for i, v in enumerate(row):
        if v > best:
            best, bi = v, i
    return bi, best


def cmp_logits(pa, pb, vocab, limit=0):
    A, B = read_logits(pa, vocab), read_logits(pb, vocab)
    n = min(len(A), len(B))
    print("шагов: A %d, B %d; сравниваю %d; словарь %d" % (len(A), len(B), n, vocab))
    bad, worst_all, worst_top1, rows = 0, 0.0, 0.0, []
    for t in range(n):
        ia, va = argmax(A[t])
        ib, vb = argmax(B[t])
        mx = max(abs(x - y) for x, y in zip(A[t], B[t]))
        d1 = abs(va - vb)
        same = ia == ib
        bad += 0 if same else 1
        worst_all = max(worst_all, mx)
        worst_top1 = max(worst_top1, d1)
        rows.append((t, ia, ib, same, mx, d1))
    show = rows if not limit else rows[:limit]
    for t, ia, ib, same, mx, d1 in show:
        print("шаг %3d  argmax %8d / %8d  %s  max_abs_all %.3e  d_top1 %.3e"
              % (t, ia, ib, "ок " if same else "РАСХ", mx, d1))
    if limit and len(rows) > limit:
        print("... ещё %d шагов" % (len(rows) - limit))
    print("ИТОГ: шагов %d, расхождений argmax %d, max_abs_all %.3e, max d_top1 %.3e"
          % (n, bad, worst_all, worst_top1))
    return 0 if bad == 0 else 1


def wait_health(port, proc, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=2):
                return True
        except Exception:
            time.sleep(1.0)
    return False


def run_serve(cfg_name, port, tokens, gen, env_pairs, seed, out_path, topk):
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import needle_128k as N  # noqa: E402  (тот же промпт, что в needle-прогонах)
    cfg = json.loads((ROOT / "harness" / "config" / ("%s.json" % cfg_name)).read_text(encoding="utf-8"))
    cfg["port"] = port
    tmp_cfg = pathlib.Path(r"E:\tmp\gen-compare-%d.json" % port)
    tmp_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    server_log = pathlib.Path(r"E:\tmp\gen-compare-%d-server.log" % port)
    env = dict(os.environ)
    for kv in env_pairs:
        k, _, v = kv.partition("=")
        env[k] = v
    with server_log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
             "--engine", "strata", "--config", str(tmp_cfg), "--port", str(port)],
            cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT, env=env)
    try:
        if not wait_health(port, proc):
            raise SystemExit("сервер не поднялся (%s), лог: %s" % (cfg_name, server_log))
        rng = random.Random(seed)
        code = N.make_code(rng)
        prompt = N.build(tokens, code, "mid", seed)
        body = json.dumps({"model": cfg.get("model_name", cfg_name),
                           "messages": [{"role": "user", "content": prompt}],
                           "max_tokens": gen, "temperature": 0,
                           "logprobs": True, "top_logprobs": topk,
                           "chat_template_kwargs": {"enable_thinking": False}}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=body, headers={"Content-Type": "application/json"})
        t0 = time.time()
        resp = None
        for attempt in range(60):   # 503 while the engine is still loading: health answers before the model is ready
            try:
                with urllib.request.urlopen(req, timeout=7200) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code != 503 or attempt == 59:
                    raise
                time.sleep(5)
        ms = (time.time() - t0) * 1000.0
        lp = ((resp.get("choices") or [{}])[0].get("logprobs") or {}).get("content") or []
        steps = []
        for e in lp:
            tops = e.get("top_logprobs") or []
            steps.append({"bytes": e.get("bytes"), "token": e.get("token"), "logprob": e.get("logprob"),
                          "top1": (tops[0].get("logprob") if tops else None)})
        rec = {"cfg": cfg_name, "env": env_pairs, "tokens": tokens, "gen": gen, "seed": seed,
               "code": code, "ms": round(ms, 1), "steps": steps}
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)
        print("%s: %d шагов за %.0f мс -> %s" % (cfg_name, len(steps), ms, out_path))
        return rec
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, text=True)


def run_logits(exe, out, n, tokens, seed, env_pairs):
    """Снять --dump-full-logits тем же интерфейсом, что tools/qwen35/kl.py: ids <= 4096 (лимит строки 32k)."""
    model = r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
    env = dict(os.environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    for kv in env_pairs:
        k, _, v = kv.partition("=")
        env[k] = v
    rng = random.Random(seed)
    ids = [rng.randrange(100, 200000) for _ in range(tokens)]
    assert sum(len(str(i)) + 1 for i in ids) < 32000, "слишком длинный --tokens для командной строки"
    cmd = [exe, "--native", model, "--max-context", "4096", "--chunk", "128", "--batch", "1", "--no-graph",
           "--prefill", "2048", "--att-mb", "64", "--vram-reserve-mib", "512", "--mtp", "0", "--kv-type", "q4_0",
           "--tokens", ",".join(map(str, ids)), "--n", str(n), "--dump-full-logits", out]
    r = subprocess.run(cmd, cwd=os.path.dirname(exe), env=env, capture_output=True, text=True, timeout=7200)
    if r.returncode != 0:
        print(r.stdout[-400:]); print(r.stderr[-400:])
    print("%s: rc=%d -> %s" % (exe, r.returncode, out))
    return r.returncode


def cmp_steps(a, b, limit=0):
    sa, sb = a["steps"], b["steps"]
    n = min(len(sa), len(sb))
    print("шагов: A %d, B %d; сравниваю %d" % (len(sa), len(sb), n))
    bad, worst, rows = 0, 0.0, []
    for t in range(n):
        ba, bb = sa[t].get("bytes"), sb[t].get("bytes")
        la, lb = sa[t].get("logprob"), sb[t].get("logprob")
        same = ba == bb
        d = abs((la or 0.0) - (lb or 0.0)) if la is not None and lb is not None else float("nan")
        if same and la is not None and lb is not None:
            worst = max(worst, d)
        bad += 0 if same else 1
        rows.append((t, sa[t].get("token"), sb[t].get("token"), same, d))
    for t, ta, tb_, same, d in (rows if not limit else rows[:limit]):
        print("шаг %3d  A %-24r B %-24r %s  d_logprob %.3e"
              % (t, ta, tb_, "ок " if same else "РАСХ", d))
    if limit and len(rows) > limit:
        print("... ещё %d шагов" % (len(rows) - limit))
    print("ИТОГ: шагов %d, расхождений токена %d, max |d_logprob| на совпавших %.3e" % (n, bad, worst))
    return 0 if bad == 0 else 1


def selftest():
    with open(os.devnull, "w"):
        pass
    import tempfile
    V = 8
    with tempfile.TemporaryDirectory() as td:
        pa, pb = os.path.join(td, "a.bin"), os.path.join(td, "b.bin")
        rows = [[0.1 * (i + 3 * t) for i in range(V)] for t in range(3)]
        for p, rr in ((pa, rows), (pb, [list(r) for r in rows])):
            a = array.array("f")
            for r in rr:
                a.extend(r)
            with open(p, "wb") as f:
                a.tofile(f)
        if cmp_logits(pa, pb, V) != 0:
            print("ОТКАЗ: одинаковые логиты признаны разными")
            return 1
        rr = [list(r) for r in rows]
        rr[2][0] = 100.0                            # подмена argmax на шаге 2: был 7, стал 0
        a = array.array("f")
        for r in rr:
            a.extend(r)
        with open(pb, "wb") as f:
            a.tofile(f)
        if cmp_logits(pa, pb, V) != 1:
            print("ОТКАЗ: подмена argmax не поймана")
            return 1
        ra = {"steps": [{"bytes": [1], "token": "a", "logprob": -0.5},
                        {"bytes": [2], "token": "b", "logprob": -0.25}]}
        rb = {"steps": [{"bytes": [1], "token": "a", "logprob": -0.5},
                        {"bytes": [3], "token": "c", "logprob": -0.75}]}
        if cmp_steps(ra, rb) != 1:
            print("ОТКАЗ: расхождение токена в serve-режиме не поймано")
            return 1
    print("selftest ок: равные логиты 0, подмена argmax 1, расхождение токена 1")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode")
    pl = sub.add_parser("logits")
    pl.add_argument("a")
    pl.add_argument("b")
    pl.add_argument("--vocab", type=int, default=V_DEFAULT)
    pl.add_argument("--limit", type=int, default=0)
    ps = sub.add_parser("serve")
    ps.add_argument("--cfg", default="")
    ps.add_argument("--cfg-a", default="")
    ps.add_argument("--cfg-b", default="")
    ps.add_argument("--tokens", type=int, default=78000)
    ps.add_argument("--gen", type=int, default=64)
    ps.add_argument("--port", type=int, default=8086)
    ps.add_argument("--seed", type=int, default=20261106)
    ps.add_argument("--topk", type=int, default=5)
    ps.add_argument("--env-a", action="append", default=[])
    ps.add_argument("--env-b", action="append", default=[])
    ps.add_argument("--out", default="")
    ps.add_argument("--limit", type=int, default=0)
    pr = sub.add_parser("run")
    pr.add_argument("--exe", required=True)
    pr.add_argument("--out", required=True)
    pr.add_argument("--n", type=int, default=2)
    pr.add_argument("--tokens", type=int, default=4096)
    pr.add_argument("--seed", type=int, default=20261106)
    pr.add_argument("--env", action="append", default=[])
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.mode == "run":
        return run_logits(a.exe, a.out, a.n, a.tokens, a.seed, a.env)
    if a.mode == "logits":
        return cmp_logits(a.a, a.b, a.vocab, a.limit)
    if a.mode == "serve":
        base = a.out or r"E:\tmp\gen-cmp"
        ra = run_serve(a.cfg, a.port, a.tokens, a.gen, a.env_a, a.seed, base + "-a.json", a.topk)
        rb = run_serve(a.cfg, a.port + 1, a.tokens, a.gen, a.env_b, a.seed, base + "-b.json", a.topk)
        return cmp_steps(ra, rb, a.limit)
    print("нужен режим: logits | serve | --selftest")
    return 2


if __name__ == "__main__":
    sys.exit(main())
