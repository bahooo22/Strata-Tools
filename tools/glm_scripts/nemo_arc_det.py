#!/usr/bin/env python3
"""ARC determinism probe for the nemotron HTTP server.

Sends the first N arc_challenge_test prompts (same prompt format as w23 quality_eval) to
/v1/chat/completions and saves each response to a JSONL file.  A second run can be compared
byte-for-byte against the first (--compare A B): every record's content hash must match.
"""
import argparse
import hashlib
import json
import pathlib
import sys
import time
import urllib.request

EVALS = pathlib.Path(r"F:/tmp/evals")
STOP = ["<|im_end|>", "<|im_start|>"]


def arc_prompts(n):
    sys.path.insert(0, r"F:/tmp/pylibs")
    import pyarrow.parquet as pq
    rows = pq.read_table(EVALS / "arc_challenge_test.parquet").to_pylist()[:n]
    out = []
    for i, r in enumerate(rows):
        ch = r["choices"]
        labels = list(ch["label"])
        texts = list(ch["text"])
        prompt = ("Question: %s\n%s\nAnswer with a single letter (%s)."
                  % (r["question"], "\n".join("%s. %s" % (labels[j], texts[j]) for j in range(len(texts))),
                     ", ".join(labels)))
        out.append((i, prompt))
    return out


def ask(port, prompt, timeout):
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 8192, "temperature": 0,
            "stop": STOP, "chat_template_kwargs": {"enable_thinking": False}}
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.load(r)
    ch = resp["choices"][0]
    text = ch.get("message", {}).get("content") or ""
    if "<|im_end|>" in text:
        text = text.split("<|im_end|>", 1)[0]
    return text, resp.get("usage") or {}, ch.get("finish_reason") or ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8198)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--compare", nargs=2)
    a = ap.parse_args()
    if a.compare:
        def load(p):
            return [json.loads(l) for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
        x, y = load(a.compare[0]), load(a.compare[1])
        if len(x) != len(y):
            print(f"LEN DIFF {len(x)} != {len(y)}")
            return 1
        bad = [i for i in range(len(x)) if x[i].get("sha") != y[i].get("sha")]
        for i in range(len(x)):
            print(f"q{i}: sha={x[i]['sha'][:16]} len={len(x[i]['answer'])} tok={x[i].get('completion_tokens')} "
                  f"t1={x[i].get('t_s'):.1f}s t2={y[i].get('t_s'):.1f}s {'OK' if i not in bad else 'DIFF'}")
        print("identical" if not bad else f"DIFFER: {bad}")
        return 0 if not bad else 1
    pr = arc_prompts(a.start + a.n)[a.start:]
    with open(a.out, "w", encoding="utf-8") as f:
        for i, prompt in pr:
            t0 = time.time()
            text, usage, finish = ask(a.port, prompt, a.timeout)
            dt = time.time() - t0
            rec = {"i": i, "answer": text, "sha": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                   "completion_tokens": usage.get("completion_tokens"), "prompt_tokens": usage.get("prompt_tokens"),
                   "finish": finish, "t_s": round(dt, 2)}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"q{i}: t={dt:.1f}s tok={usage.get('completion_tokens')} len={len(text)} sha={rec['sha'][:16]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
