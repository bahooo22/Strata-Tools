"""Текстовый A/B генерации q36: два env на одном конфиге, сравнение ответа и SHA.

    python ab_gen.py <cfg> <chars> <port> <env-a> <env-b> [--gen 16] [--out E:/tmp/ab.json]

env-a/env-b — строки вида K=V; сервер поднимается на каждый прогон и гасится.
"""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
cfg_name, chars, port = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
env_a, env_b = sys.argv[4], sys.argv[5]
gen = 16
out_path = r"E:\tmp\ab_gen.json"
args = sys.argv[6:]
for i, a in enumerate(args):
    if a == "--gen":
        gen = int(args[i + 1])
    if a == "--out":
        out_path = args[i + 1]

master = pathlib.Path(r"E:\tmp\master.txt").read_text(encoding="utf-8", errors="replace")[:chars]
cfg = json.loads((ROOT / "harness" / "config" / ("%s.json" % cfg_name)).read_text(encoding="utf-8"))
cfg["port"] = port
tmp_cfg = pathlib.Path(r"E:\tmp\ab-gen-%d.json" % port)
tmp_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def run(env_pair):
    env = dict(os.environ)
    k, _, v = env_pair.partition("=")
    env[k] = v
    log = pathlib.Path(r"E:\tmp\ab-gen-%d-server.log" % port)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
             "--engine", "strata", "--config", str(tmp_cfg), "--port", str(port)],
            cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT, env=env)
    try:
        for _ in range(240):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            time.sleep(2)
        body = json.dumps({"model": cfg.get("model_name", cfg_name),
                           "messages": [{"role": "user", "content": master}],
                           "max_tokens": gen, "temperature": 0,
                           "chat_template_kwargs": {"enable_thinking": False}}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=body, headers={"Content-Type": "application/json"})
        resp = None
        for attempt in range(60):
            try:
                with urllib.request.urlopen(req, timeout=3600) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code != 503 or attempt == 59:
                    raise
                time.sleep(5)
        msg = (resp.get("choices") or [{}])[0].get("message") or {}
        text = msg.get("content") or msg.get("reasoning_content") or ""
        return {"env": env_pair, "text": text,
                "sha": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
                "usage": resp.get("usage")}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


a = run(env_a)
b = run(env_b)
rec = {"cfg": cfg_name, "chars": chars, "gen": gen, "a": a, "b": b,
       "same_sha": a["sha"] == b["sha"], "same_text": a["text"] == b["text"]}
pathlib.Path(out_path).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: rec[k] for k in ("cfg", "chars", "gen", "same_sha", "same_text")}, ensure_ascii=False))
print("A:", a["sha"], repr(a["text"][:80]))
print("B:", b["sha"], repr(b["text"][:80]))
print("saved", out_path)
