#!/usr/bin/env python3
"""Fire several /v1/chat/completions requests at once and print each answer's sha256 + wall time.

Used for the STRATA_NEMOTRON_SEQS>1 continuous batching parity check: with SEQS=2 the requests overlap in
the decode slots and every answer must still match its solo sha256.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import time
import urllib.request


def one(port, path):
    body = open(path, "rb").read()
    t0 = time.time()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        obj = json.loads(r.read().decode("utf-8"))
    dt = time.time() - t0
    ch = obj["choices"][0]
    c = ch.get("message", {}).get("content", "")
    return path, dt, len(c), hashlib.sha256(c.encode("utf-8")).hexdigest()[:16], ch.get("finish_reason"), obj.get("usage")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8198)
    ap.add_argument("jsons", nargs="+")
    a = ap.parse_args()
    t0 = time.time()
    with cf.ThreadPoolExecutor(len(a.jsons)) as ex:
        futs = [ex.submit(one, a.port, j) for j in a.jsons]
        for f in cf.as_completed(futs):
            p, dt, ln, sha, fin, us = f.result()
            print(f"{p}: t={dt:.2f}s len={ln} sha={sha} finish={fin} usage={us}", flush=True)
    print(f"wall={time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
