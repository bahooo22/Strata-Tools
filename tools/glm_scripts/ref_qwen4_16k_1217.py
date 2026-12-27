#!/usr/bin/env python
"""ref_qwen4_16k_1217.py — эталон qwen4 (abiray, terminal/engine/strata.exe) на окне 16k: reps повторов,
nostop gen 256, pp/tg из лога движка (как series_ab-new_ns.py, но окно 16384 токенов по пути 32k: kv fp16).

python -X utf8 ref_qwen4_16k_1217.py --reps 3 [--port 8350] [--exe PATH]
"""
import argparse
import json
import pathlib
import random
import sys
import time
import types

WT = pathlib.Path(r"C:/Projects/Strata-Tools/bench")
sys.path.insert(0, str(WT))
import ctx_bench as cb  # noqa: E402

CAND = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/engine/strata.exe")
WORK = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-17_session/nemotron/ref-qwen4-16k")
OUT = WORK / "series-nostop"


def ask_nostop(port, prompt, gen):
    import json as _j
    import urllib.request as _u
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": gen, "temperature": 0}
    req = _u.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=_j.dumps(body).encode(),
                     headers={"Content-Type": "application/json"})
    try:
        with _u.urlopen(req, timeout=3600) as r:
            j = _j.load(r)
    except _u.HTTPError as e:
        raise RuntimeError("HTTP %d: %s" % (e.code, e.read().decode("utf-8", "replace")[:500]))
    ch = j["choices"][0]
    m = ch.get("message") or {}
    return (m.get("content") or m.get("reasoning_content") or ""), (j.get("usage") or {}), (ch.get("finish_reason") or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--port", type=int, default=8350)
    ap.add_argument("--exe", default="")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    tag = "final-abiray-16k-full"
    log_path = OUT / (tag + "-engine.log")
    js = OUT / (tag + ".jsonl")
    existing = []
    if js.is_file():
        for line in js.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.append(json.loads(line))
    cb.WINDOWS["32k"] = 16384          # окно 16k: тот же путь, что 32k (kv fp16)
    win = "32k"
    a.port = cb._free_port(a.port)
    srv = types.SimpleNamespace(model="abiray", window=win, exe=(a.exe or str(CAND)), prefill="4096",
                                port=a.port, ckpt_n=0, out=str(OUT), tag=tag)
    print("ref qwen4 16k: %d new repeats, %d existing, port %d" % (a.reps, len(existing), a.port), flush=True)
    p = cb.start_server(srv, tag, OUT)
    rows = []
    try:
        if not cb.wait_health(a.port, 1500):
            raise RuntimeError("serve did not start (see %s)" % log_path)
        ctx = cb.WINDOWS[win]
        target = min(int(ctx * 0.9), ctx - 256 - 6144)
        corpus = cb.load_corpus(int(target * cb.CHARS_PER_TOKEN), seed=7)[: int(target * cb.CHARS_PER_TOKEN)]
        rnd = random.Random(7)
        n = cb.make_needle(rnd)
        q = cb.needle_question(n)
        prompt = cb.insert_at(corpus, n["text"], 0.5) + "\n\n" + q
        for rep in range(a.reps):
            row = {"rep": len(existing) + rep, "needle": n["code"], "number": n["number"]}
            for attempt in range(4):
                try:
                    before = len(cb.engine_lines(log_path))
                    t0 = time.time()
                    ans, usage, fin = ask_nostop(a.port, prompt, 256)
                    row.update(latency_s=round(time.time() - t0, 1), answer_head=ans[:120],
                               completion_tokens=usage.get("completion_tokens"), **cb.hit(ans, n))
                    er = cb.engine_lines(log_path)
                    if len(er) > before:
                        row.update(pp_tok_s=er[-1][0], tg_tok_s=er[-1][1],
                                   engine_prompt_tokens=er[-1][2], engine_gen_tokens=er[-1][3])
                    break
                except RuntimeError as e:
                    if "leaves no room" in str(e) and attempt < 3:
                        corpus = corpus[: int(len(corpus) * 0.85)]
                        prompt = cb.insert_at(corpus, n["text"], 0.5) + "\n\n" + q
                        continue
                    row["error"] = str(e)[:400]
                    break
            rows.append(row)
            print("rep %d: pp=%s tg=%s hit=%s" % (row["rep"], row.get("pp_tok_s"), row.get("tg_tok_s"),
                                                  row.get("hit_full")), flush=True)
            allrows = existing + rows
            js.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in allrows) + "\n", encoding="utf-8")
    finally:
        try:
            p.terminate()
            p.wait(timeout=90)
        except Exception:
            p.kill()
        time.sleep(6)
    allrows = existing + rows
    pp = [r["pp_tok_s"] for r in allrows if r.get("pp_tok_s")]
    tg = [r["tg_tok_s"] for r in allrows if r.get("tg_tok_s")]
    med = lambda xs: round(sorted(xs)[len(xs) // 2], 1) if xs else None  # noqa: E731
    summary = {"window": "16k", "tag": tag, "rows": allrows, "pp_median": med(pp), "tg_median": med(tg)}
    (OUT / (tag + "-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("window", "pp_median", "tg_median")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
