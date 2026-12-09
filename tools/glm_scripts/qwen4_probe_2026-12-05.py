#!/usr/bin/env python
"""qwen4_probe_2026-12-05.py - one Qwen4 q4lite serve run with a parameterized engine line, parsed to one JSONL row.

For the q4lite improvement probes: kv format, prefill chunk, --spec K, engine env switches (STRATA_Q4_FUSED,
STRATA_Q4_PROFILE), and the learned expert profile (expert_profile_save in the run config).  The engine log keeps
the full stdout (pp/tg line, expert cache line, suffix drafts line, profile report if the engine prints one).

  python qwen4_probe_2026-12-05.py --pack P --trunk T --ple G --tag p2-kvq40 --out DIR --kv q4_0
  python qwen4_probe_2026-12-05.py ... --env STRATA_Q4_PROFILE=1 --arg --profile
  python qwen4_probe_2026-12-05.py ... --save-profile D:/Strata/profiles/abiray-learned.bin
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
EXE = pathlib.Path(r"G:/tmp/build-q4lite-geom/strata.exe")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
PROFILE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)", re.S)
HIT = re.compile(r"decode expert cache hit rate:\s*([\d.]+)%.*?(\d+)\s+more read by the GPU over PCIe")
DRAFTS = re.compile(r"suffix drafts:\s*\d+\s+windows,\s*(\d+)\s+of\s+(\d+)\s+drafts accepted")
SLOTS = re.compile(r"expert cache\s+(\d+)\s+slots,\s*([\d.]+)\s*GiB")



def _free_port(port):
    import socket
    for p in range(port, port + 20):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); s.close(); return p
        except OSError:
            s.close()
    raise SystemExit("PRECHECK: no free port from %d" % port)


def _precheck_log(log_path, drafting):
    """Fatal lines the engine writes when the start is wrong: fail fast instead of waiting for health."""
    import pathlib as _pl
    p = _pl.Path(str(log_path))
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    for bad in ("must be fp16, int8, fp8, q4_0 or k8v4", "unknown argument", "--draft-conf is required"):
        if bad in text:
            return "PRECHECK FAIL: " + bad
    if drafting and "--draft-conf" not in text:
        return "PRECHECK FAIL: DFlash2 start without --draft-conf"
    return None


def wait_health(port, secs=1200):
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
    ap.add_argument("--pack", required=True)
    ap.add_argument("--trunk", required=True)
    ap.add_argument("--ple", required=True)
    ap.add_argument("--exe", default=str(EXE))
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--kv", default="fp16")
    ap.add_argument("--chunk", type=int, default=2048)
    ap.add_argument("--spec", type=int, default=2)
    ap.add_argument("--server-root", default=str(ROOT))
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt-tokens", type=int, default=12000)
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--arg", action="append", default=[])
    ap.add_argument("--user-arg", action="append", default=[])
    ap.add_argument("--draft-conf-auto", action="store_true")
    ap.add_argument("--spec-auto", action="store_true")
    ap.add_argument("--save-profile", default="")
    ap.add_argument("--drafting", default="")            # dflash2 | mtp | off (the server builds the engine's draft flags itself)
    ap.add_argument("--draft-pack", default="")
    ap.add_argument("--draft-family", default="qwen4")
    ap.add_argument("--draft-tap-opt", default="block-input")
    ap.add_argument("--no-expert-profile", action="store_true")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    a.port = _free_port(a.port)
    log = out / (a.tag + "-engine.log")
    args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
            "--expert-cache", "auto", "--spec", str(a.spec), "--prefill", str(a.chunk),
            "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", a.kv]
    if not a.no_expert_profile:
        args += ["--expert-profile", str(PROFILE)]
    if a.save_profile:
        args += ["--expert-profile-save", a.save_profile]
    args += list(a.arg)
    env_extra = {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    for e in a.env:
        k, _, v = e.partition("=")
        env_extra[k] = v
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": a.tag,
           "arch": "qwen4exp_q4_lite", "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)], "log": str(log),
           "port": a.port, "lazy_load": False, "min_free_vram_mib": 0, "env": env_extra}
    cfg["kv"] = a.kv
    if a.draft_conf_auto:
        cfg["draft_conf"] = "auto"
    if a.spec_auto:
        cfg["spec"] = "auto"
    if a.user_arg:
        cfg["user_args"] = list(a.user_arg)
    if a.save_profile:
        cfg["expert_profile_save"] = a.save_profile
    if a.drafting:
        cfg["drafting"] = a.drafting
    if a.draft_pack:
        cfg["draft_model"] = a.draft_pack
        cfg["dflash2"] = {"pack": a.draft_pack, "family": a.draft_family, "tap": a.draft_tap_opt}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q4probe-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, **{k: v for k, v in env_extra.items() if k != "PATH"}}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(pathlib.Path(a.server_root)), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rec = {"tag": a.tag, "ctx": a.ctx, "kv": a.kv, "chunk": a.chunk, "spec": a.spec, "env": a.env, "args": a.arg}
    try:
        t0 = time.time()
        if not wait_health(a.port):
            rec["error"] = "serve did not start"
            rc = 2
        else:
            rec["start_s"] = round(time.time() - t0, 1)
            master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox. "
            prompt = (master * (1 + a.prompt_tokens * 4 // max(len(master), 1)))[: a.prompt_tokens * 4]
            body = {"messages": [{"role": "user", "content": prompt + "\n\nReply with the single word OK."}],
                    "max_tokens": a.gen, "temperature": 0}
            data = json.dumps(body).encode()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=data,
                                         headers={"Content-Type": "application/json"})
            t2 = time.time()
            with urllib.request.urlopen(req, timeout=1800) as r:
                resp = json.load(r)
            rec["wall_s"] = round(time.time() - t2, 2)
            rec["usage"] = resp.get("usage")
            time.sleep(3)   # let serve print its per-request lines
            rc = 0
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(3)
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    m = LINE.search(text)
    if m:
        rec.update({"prompt_tokens": int(m.group(1)), "pp_tok_s": float(m.group(2)),
                    "generated": int(m.group(3)), "tg_tok_s": float(m.group(4))})
    m = HIT.search(text)
    if m:
        rec.update({"cache_hit_pct": float(m.group(1)), "pcie_reads": int(m.group(2))})
    m = DRAFTS.search(text)
    if m:
        rec.update({"drafts_ok": int(m.group(1)), "drafts_tried": int(m.group(2))})
    m = SLOTS.search(text)
    if m:
        rec.update({"slots": int(m.group(1)), "cache_gib": float(m.group(2))})
    with (out / "probe-raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec[k] for k in ("tag", "pp_tok_s", "tg_tok_s", "cache_hit_pct", "slots", "drafts_ok", "drafts_tried") if k in rec}, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
