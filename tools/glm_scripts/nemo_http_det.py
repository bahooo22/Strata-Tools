#!/usr/bin/env python3
"""Send the same /v1/chat/completions request N times, print sha256 and lengths.

Reusable determinism probe for the nemotron HTTP server: every response is saved
to <outdir>/det_r<i>.json and the content hash is printed; the last line reports
whether all N contents are byte-identical.
"""
import argparse
import hashlib
import json
import time
import urllib.request


def post(port, body):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8198)
    ap.add_argument("--json", required=True)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args()
    body = open(a.json, "rb").read()
    hs = []
    for i in range(a.n):
        t0 = time.time()
        obj = post(a.port, body)
        dt = time.time() - t0
        ch = obj["choices"][0]
        content = ch.get("message", {}).get("content", "")
        usage = obj.get("usage", {})
        h = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
        hs.append(h)
        p = f"{a.outdir}/det_r{i + 1}.json"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        print(f"run {i + 1}: t={dt:.2f}s usage={usage} len={len(content)} sha={h} finish={ch.get('finish_reason')}", flush=True)
    print("identical" if len(set(hs)) == 1 else "DIFFER: " + ",".join(hs))


if __name__ == "__main__":
    main()
