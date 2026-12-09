#!/usr/bin/env python
"""repro_8416.py - osnoser1's four-request repro for PR #8416 (dflash2 draft rows / chained lookup).

The sequence: cold-recall 32k, new-code, new-code-es, then the `language` rewrite (652 in / 559 out) that hit
"native ERR dflash2: draft rows out of range" before the chunked-feed fix (7544b1a). Flags follow the report
(int8 KV, kv-resident, suffix drafts, lookup 16 / chain 2, prompt-cache-tail), the context is trimmed to what an
8 GB card holds with this pack; the trigger is the chained lookup, not the window size.

  python -X utf8 repro_8416.py --exe G:/tmp/build-df2-fix/strata.exe --out DIR
"""
from __future__ import annotations

import argparse
import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/docs/tools")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
TERMINAL = ROOT / "terminal"
PACK = r"D:/Strata/packs/qwen4-abiray-iq4"
TRUNK = r"D:/Strata/qwen4/trunk-abiray-iq4.gguf"
PLE = r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf"
DRAFT = r"C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4-selq4.pack"
VOCAB = r"C:/Projects/Strata-3060Ti/engine/terminal/data/draft_vocab_cyrillic.bin"
TOKENIZER = r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer"

CODE = '''def rolling_max(numbers):
    """ From a given list of integers, generate a list of rolling maximum element found until given moment
    in the sequence.
    >>> rolling_max([1, 2, 3, 2, 3, 4, 2])
    [1, 2, 3, 3, 3, 4, 4]
    """
'''
REWRITE = ("Перепиши текст ниже на испанский, сохранив фрагмент кода дословно и все числа: "
           "The server keeps a ring of 2048 positions and a window of 16; after 3 retries it gives up at step 7. "
           + " ".join(["El sistema procesa los datos del usuario y guarda el resultado en el registro interno."] * 8)
           + "\n\n" + CODE + "\n" + " ".join(["Guard the snippet exactly as written, do not touch its logic."] * 6))


def _free_port(start=8193):
    for p in range(start, start + 30):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p)); return p
            except OSError:
                continue
    raise RuntimeError("no free port")


def wait_health(port, secs=1800):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"G:/tmp/build-df2-fix/strata.exe")
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--alias", action="store_true")
    ap.add_argument("--tag", default="repro-8416")
    ap.add_argument("--server-root", default=r"C:/Projects/Strata-3060Ti/tmp/wt-df2-fix/terminal")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    log = out / ("%s-engine.log" % a.tag)
    args = ["--pack", PACK, "--native", TRUNK, "--native-dense-gguf", TRUNK, "--ple-gguf", PLE,
            "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
            "--prefill", "4096", "--ple-io", "direct", "--max-context", str(a.ctx),
            "--kv", "int8", "--kv-resident", "20480", "--vram-reserve-mib", "768",
            "--spec", "6", "--suffix-draft", "3", "--lookup-max-t", "16", "--lookup-chain", "2",
            "--spec-min-p", "0.5", "--mtp-draft-vocab", VOCAB,
            "--conversation-cache-mib", "4096", "--conversation-cache-slots", "4", "--prompt-cache-tail",
            "--short-read", "0"]
    if a.alias:
        args.append("--prefill-head-alias")
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args, "tokenizer": TOKENIZER,
           "drafting": "dflash2", "draft_model": DRAFT, "draft_conf": 0.35,
           "dflash2": {"pack": DRAFT, "family": "qwen4", "tap": "block-input"},
           "env": dict(e.partition("=")[::2] for e in a.env) ,
           "model_name": "repro-8416", "arch": "qwen4exp_q4_lite", "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)],
           "log": str(log), "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("repro8416-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {"PATH": str(CUDA) + ";" + __import__("os").environ.get("PATH", "")}
    for e in a.env:
        k, _, v = e.partition("=")
        env[k] = v
    serve_out = (out / (a.tag + "-serve.log")).open("w", encoding="utf-8", errors="replace")
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=a.server_root, env={**__import__("os").environ, **env},
                         stdout=serve_out, stderr=subprocess.STDOUT)
    rows = []
    try:
        if not wait_health(port):
            print("serve did not start (see repro-8416-engine.log)"); return 2
        base = (pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/docs/tools/ctx_bench.py").is_file())
        import ctx_bench as cb
        corpus = cb.load_corpus(int(a.ctx * 0.55 * cb.CHARS_PER_TOKEN))
        reqs = [("cold-recall", corpus + "\n\nКакой файл упомянут первым? Ответь одной строкой.", 64, 1),
                ("new-code", "Напиши функцию на Python: поиск максимума в скользящем окне. Кратко.", 512, 1),
                ("new-code-es", "Escribe una funcion en Python que invierta una lista. Breve.", 512, 1),
                ("language-rewrite", REWRITE, 559, 1)]
        for name, prompt, gen, n in reqs:
            body = {"messages": [{"role": "user", "content": prompt}] * n, "max_tokens": gen, "temperature": 0}
            t0 = time.time()
            err = ""
            ans = ""
            try:
                req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                             data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=3600) as r:
                    j = json.load(r)
                ans = ((j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            except urllib.error.HTTPError as e:
                err = "HTTP %d: %s" % (e.code, e.read().decode("utf-8", "replace")[:300])
            except Exception as e:
                err = "%s: %s" % (type(e).__name__, e)
            import hashlib as _h
            rows.append({"request": name, "sec": round(time.time() - t0, 1), "error": err,
                         "answer_head": ans[:100], "answer": ans,
                         "answer_sha": _h.sha256(ans.encode("utf-8")).hexdigest()})
            print(json.dumps({"request": name, "error": err[:120], "sec": rows[-1]["sec"]}, ensure_ascii=False), flush=True)
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    (out / (a.tag + ".jsonl")).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    bad = [r for r in rows if r["error"]]
    print(json.dumps({"requests": len(rows), "errors": len(bad), "error_list": [r["error"][:80] for r in bad]}, ensure_ascii=False))
    return 0 if not bad else 3


if __name__ == "__main__":
    raise SystemExit(main())
