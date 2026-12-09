#!/usr/bin/env python
"""qwen4_agent_bench_2026-12-06.py - the agent-turn benchmark: 5 turns of a growing conversation with tool results.

Rather than one big prompt, this sends what an agent loop sends: turn 1 a task; every next turn carries the
assistant's previous answer plus a tool_result block (0.5-2k tokens of plausible tool output) and a new
instruction.  Per turn it records prompt_tokens (and how many are new), completion_tokens, cached_tokens, the
wall time, and pp/tg parsed from the engine's per-request line; the sum is the "time of the agent scenario".

  python qwen4_agent_bench_2026-12-06.py --pack P --trunk T --ple G --tag base --out DIR --spec 2 --gen 256
  python qwen4_agent_bench_2026-12-06.py ... --tag df2 --spec 6 --drafting dflash2 --draft-pack C:/Strata/packs/qwen4-dflash2/qwen4-dflash2-q4.pack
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
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-dflash2-q4")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)")

TASK = "Ты — агент в репозитории. Реши задачу: найти, почему тест падает, и предложи правку. Отвечай кратко."
TOOL = ("{tool} вернул:\n" + ("file src/module_{i}.cpp line {i}: the assertion failed at run {i}; stack: foo->bar->baz; "
        "context: the cache holds {j} entries, eviction ran {k} times; " * 40))
QUESTIONS = [
    "Где ошибка? Дай первую гипотезу и следующий инструмент.",
    "Вот вывод ещё одного инструмента. Что дальше?",
    "Сформулируй точную правку в одном абзаце.",
    "Какие два риска у этой правки?",
    "Итог: одна строка, что менять.",
]



def _free_port(port):
    import socket
    for p in range(port, port + 20):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); s.close(); return p
        except OSError:
            s.close()
    raise SystemExit("PRECHECK: no free port from %d" % port)


def _precheck_log(log_path, drafting, k2b=False):
    """Fatal lines the engine writes when the start is wrong: fail fast instead of waiting for health."""
    import pathlib as _pl
    p = _pl.Path(str(log_path))
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    for bad in ("must be fp16, int8, fp8, q4_0 or k8v4", "unknown argument", "--draft-conf is required"):
        if bad in text:
            return "PRECHECK FAIL: " + bad
    if k2b:
        import re as _re
        m = _re.search(r"engine started:.*", text)
        if not m:
            return "PRECHECK FAIL: no engine started line"
        line = m.group(0)
        if "--draft " in line + " ":
            return "PRECHECK FAIL: K2b on but drafter started"
        if "--spec 2" not in line:
            return "PRECHECK FAIL: K2b rule did not fire (no --spec 2)"
        return None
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
    ap.add_argument("--exe", default=r"G:/tmp/build-q4lite-df2/strata.exe")
    ap.add_argument("--mode", choices=("qwen4", "q36"), default="qwen4")
    ap.add_argument("--arch", default="qwen4exp_q4_lite")
    ap.add_argument("--tokenizer", default=str(TOKENIZER))
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--kv", default="fp16")
    ap.add_argument("--chunk", type=int, default=2048)
    ap.add_argument("--spec", type=int, default=2)
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--turns", type=int, default=5)
    ap.add_argument("--prompt-tokens", type=int, default=12000)
    ap.add_argument("--server-root", default=str(ROOT))
    ap.add_argument("--port", type=int, default=8189)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--drafting", default="")
    ap.add_argument("--draft-pack", default="")
    ap.add_argument("--draft-conf-auto", action="store_true")
    ap.add_argument("--spec-auto", action="store_true")
    ap.add_argument("--k2b", action="store_true")
    ap.add_argument("--draft-tap-opt", default="block-input")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--arg", action="append", default=[])
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    a.port = _free_port(a.port)
    log = out / (a.tag + "-engine.log")
    if log.is_file():
        log.unlink()
    if a.mode == "q36":
        args = ["--native", a.trunk, "--max-context", str(a.ctx), "--chunk", "128", "--batch", "1",
                "--prefill", "2048", "--mtp", "0"] + list(a.arg) + list(a.extra)
    else:
        args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
                "--expert-profile", r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin", "--expert-cache", "auto",
                "--spec", str(a.spec), "--prefill", str(a.chunk), "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", a.kv]
        args += list(a.arg) + list(a.extra)
    env_extra = {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    for e in a.env:
        k, _, v = e.partition("=")
        env_extra[k] = v
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
           "tokenizer": a.tokenizer if pathlib.Path(a.tokenizer).is_dir() else "",
           "model_name": a.tag,
           "arch": a.arch, "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)], "log": str(log),
           "port": a.port, "lazy_load": False, "min_free_vram_mib": 0, "env": env_extra}
    if a.drafting:
        cfg["drafting"] = a.drafting
    cfg["kv"] = a.kv
    if a.draft_conf_auto:
        cfg["draft_conf"] = "auto"
    if a.spec_auto:
        cfg["spec"] = "auto"
    if a.k2b:
        cfg["draft_off_when_cached"] = True
    if a.draft_pack:
        cfg["draft_model"] = a.draft_pack
        cfg["dflash2"] = {"pack": a.draft_pack, "family": "qwen4", "tap": a.draft_tap_opt}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q4agent-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, **{k: v for k, v in env_extra.items() if k != "PATH"}}
    serve_log = (out / (a.tag + "-serve.log")).open("w", encoding="utf-8", errors="replace")
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(pathlib.Path(a.server_root)), env=env,
                         stdout=serve_log, stderr=subprocess.STDOUT)
    rec = {"tag": a.tag, "spec": a.spec, "gen": a.gen, "ctx": a.ctx, "drafting": a.drafting, "turns": []}
    try:
        if not wait_health(a.port):
            rec["error"] = "serve did not start"
            print(_precheck_log(log, a.drafting, a.k2b) or "PRECHECK: serve did not start", flush=True)
            return 2
        bad = _precheck_log(log, a.drafting, a.k2b)
        if bad:
            print(bad, flush=True)
            return 4
        master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox. "
        base = (master * (1 + a.prompt_tokens * 4 // max(len(master), 1)))[: a.prompt_tokens * 4]
        messages = [{"role": "system", "content": "Ты — инженерный агент. Отвечай по делу."},
                    {"role": "user", "content": base + "\n\n" + TASK}]
        prev_prompt = 0
        t0all = time.time()
        for turn in range(a.turns):
            if turn > 0:
                tool = TOOL.format(tool="run_tests" if turn % 2 else "read_file", i=turn * 7, j=turn * 13, k=turn * 3)
                messages.append({"role": "user", "content": tool + "\n\n" + QUESTIONS[turn % len(QUESTIONS)]})
            body = {"messages": messages, "max_tokens": a.gen, "temperature": 0}
            data = json.dumps(body).encode()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=data,
                                         headers={"Content-Type": "application/json"})
            t1 = time.time()
            with urllib.request.urlopen(req, timeout=1800) as r:
                resp = json.load(r)
            lat = time.time() - t1
            ch = (resp.get("choices") or [{}])[0]
            text = (ch.get("message") or {}).get("content") or ""
            usage = resp.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            cached = int(((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0)
            rec["turns"].append({"turn": turn, "prompt_tokens": pt, "new_prompt_tokens": pt - prev_prompt,
                                 "completion_tokens": ct, "cached_tokens": cached, "latency_s": round(lat, 2),
                                 "answer_head": text[:80].replace("\n", " ")})
            prev_prompt = pt
            messages.append({"role": "assistant", "content": text})
        rec["total_s"] = round(time.time() - t0all, 1)
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(3)
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    lines = LINE.findall(text)
    for i, row in enumerate(rec["turns"]):
        if i < len(lines):
            row["pp_tok_s"] = float(lines[i][1])
            row["tg_tok_s"] = float(lines[i][3])
    with (out / "agent-raw.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    ok = sum(1 for t in rec["turns"] if t.get("pp_tok_s"))
    print(json.dumps({"tag": a.tag, "turns": len(rec["turns"]), "pp_parsed": ok,
                      "total_s": rec.get("total_s"), "detail": [(t["turn"], t["prompt_tokens"], t.get("pp_tok_s"), t.get("tg_tok_s"), t["latency_s"]) for t in rec["turns"]]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
