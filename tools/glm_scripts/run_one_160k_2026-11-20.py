"""Один прогон произвольной модели через serve-лаунчер и снятие pp/tg из engine-лога.

Зачем: grid16 работает только по FAMILIES, а модель пользователя может быть вне списка
(HauhauCS IQ4_XS / IQ4_NL). Промпт берётся из E:\\tmp\\master.txt, как у grid16.

  python -X utf8 run_one_160k_2026-11-20.py --exe <exe> --model <gguf> --log <engine.log>
      [--port 8186] [--ctx 163840] [--chars 440000] [--super 8] [--att 256] [--reserve 512]
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

_spec = importlib.util.spec_from_file_location(
    "serve_launcher_2026_11_19", pathlib.Path(__file__).with_name("serve_launcher_2026-11-19.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)


def wait_health(port: int, timeout: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False

MASTER = pathlib.Path(r"E:\tmp\master.txt")
PP_TG = re.compile(r"(\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")


def iso_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relevant_env(env: dict[str, str]) -> dict[str, str]:
    excluded = {"PREFIX_GATE_OUT", "PREFIX_GATE_RUN_ID"}
    return {key: value for key, value in sorted(env.items())
            if key not in excluded and (key.startswith(("STRATA_", "PREFIX_GATE_"))
                                        or key == "CUDA_VISIBLE_DEVICES")}


def artifact(path: Path) -> dict[str, object]:
    return {"path": str(path), "exists": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else None,
            "mtime": datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.timezone.utc).isoformat()
            if path.is_file() else None,
            "sha256": sha256_file(path) if path.is_file() else None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--port", type=int, default=8186)
    ap.add_argument("--ctx", type=int, default=163840)
    ap.add_argument("--chars", type=int, default=440000)
    ap.add_argument("--super", default="8")
    ap.add_argument("--att", type=int, default=256)
    ap.add_argument("--reserve", type=int, default=512)
    ap.add_argument("--mtp", type=int, default=0)
    ap.add_argument("--draft-vocab", type=int, default=None)
    ap.add_argument("--answer-out", type=Path, default=None)
    ap.add_argument("--graph", action="store_true", help="не ставить --no-graph (CUDA graph включён)")
    ap.add_argument("--no-thinking", action="store_true", help="отключить reasoning для короткого smoke")
    ap.add_argument("--prefill", type=int, default=2048)
    ap.add_argument("--cpu", type=int, default=0, help="--cpu-threads (0: движок сам)")
    ap.add_argument("--fa-tile", type=int, default=-1, help="--fa-tile 0..3")
    ap.add_argument("--read-windows", type=int, default=0)
    ap.add_argument("--fa", type=int, default=None)
    ap.add_argument("--fdec", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--instruction", default="Reply with one word.")
    ap.add_argument("--master", default="E:/tmp/master.txt")
    ap.add_argument("--hybrid-rows", type=int, default=0)
    ap.add_argument("--expert-slots", type=int, default=None)
    ap.add_argument("--kv-type", default="q4_0")
    ap.add_argument("--log", required=True)
    ap.add_argument("--server-root", default=str(L.CWD))
    ap.add_argument("--run-id", default="")
    ap.add_argument("--started-at", default="")
    ap.add_argument("--order", default="")
    ap.add_argument("--prompt-sha256", default="")
    ap.add_argument("--token-ids-sha256", default="")
    ap.add_argument("--provenance-out", type=Path, default=None)
    a = ap.parse_args()
    L.CWD = pathlib.Path(a.server_root)

    prompt = pathlib.Path(a.master).read_text(encoding="utf-8", errors="replace")[: a.chars]
    request_text = prompt + "\n" + a.instruction
    prompt_sha = hashlib.sha256(request_text.encode("utf-8")).hexdigest()
    if a.prompt_sha256 and prompt_sha != a.prompt_sha256:
        print("prompt SHA256 mismatch", prompt_sha, a.prompt_sha256)
        return 3
    cfg = L.profile(a.exe, pathlib.Path(a.model), a.port, a.log,
                    args_extra=["--super-chunk", a.super, "--mtp", str(a.mtp),
                                "--prefill", str(a.prefill), "--vram-reserve-mib", str(a.reserve), "--kv-type", a.kv_type]
                    + (["--draft-vocab", str(a.draft_vocab)] if a.draft_vocab is not None else [])
                    + (["--fa", str(a.fa)] if a.fa is not None else [])
                    + (["--fdec", str(a.fdec)] if a.fdec > 0 else [])
                    + (["--cpu-threads", str(a.cpu)] if a.cpu else [])
                    + (["--expert-slots", str(a.expert_slots)] if a.expert_slots is not None else [])
                    + (["--fa-tile", str(a.fa_tile)] if a.fa_tile >= 0 else []),
                    att_mb=a.att, ctx=a.ctx)
    if a.graph:
        cfg["args"] = [x for x in cfg["args"] if x != "--no-graph"]
    cfg["server_root"] = str(a.server_root)
    cfg["env"] = relevant_env(dict(os.environ))
    cdata = json.dumps(cfg, ensure_ascii=False, indent=1)
    cfgp = pathlib.Path(__import__("tempfile").gettempdir()) / f"strata-probe-{a.port}.json"
    cfgp.write_text(cdata, encoding="utf-8")
    config_copy = pathlib.Path(a.log).with_name(pathlib.Path(a.log).stem + "-config.json")
    config_copy.write_text(cdata, encoding="utf-8")
    provenance_out = a.provenance_out or pathlib.Path(a.log).with_name(
        pathlib.Path(a.log).stem + "-provenance.json")
    server_log = pathlib.Path(a.log).with_name(pathlib.Path(a.log).stem + "-server.log")
    status = "running"
    error = ""

    def write_provenance(next_status: str, next_error: str = "") -> None:
        payload = {
            "runId": a.run_id, "startedAt": a.started_at or iso_now(), "finishedAt": iso_now(),
            "order": a.order, "status": next_status, "error": next_error,
            "master": str(a.master), "chars": a.chars, "instruction": a.instruction,
            "maxTokens": a.max_tokens, "promptSha256": prompt_sha,
            "tokenIdsSha256": a.token_ids_sha256, "env": relevant_env(dict(os.environ)),
            "runOneSha256": sha256_file(pathlib.Path(__file__)),
            "config": artifact(config_copy), "engine": artifact(pathlib.Path(a.log)),
            "serverLog": artifact(server_log), "answer": artifact(a.answer_out) if a.answer_out else None,
        }
        provenance_out.parent.mkdir(parents=True, exist_ok=True)
        provenance_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")

    write_provenance(status)
    cmd = [str(L.PY), "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(a.port)]
    proc = __import__("subprocess").Popen(cmd, cwd=str(L.CWD), stdout=open(server_log, "w", encoding="utf-8", errors="replace"), stderr=__import__("subprocess").STDOUT, env={**__import__("os").environ})
    try:
        if not wait_health(a.port, 900):
            status, error = "failed", "health: no answer"
            print(error)
            return 1
        print("health ok")
        payload = {"model": "probe", "max_tokens": a.max_tokens, "temperature": 0.0,
                   "messages": [{"role": "user", "content": request_text}]}
        if a.no_thinking:
            payload.update({"reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False}})
        body = json.dumps(payload).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                ans = json.loads(r.read().decode("utf-8", "replace"))
            if a.answer_out:
                choice = (ans.get("choices") or [{}])[0]
                a.answer_out.write_text(json.dumps({
                    "content": (choice.get("message") or {}).get("content") or "",
                    "finishReason": choice.get("finish_reason"),
                    "usage": ans.get("usage"),
                }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("answer ok:", repr((ans.get("choices") or [{}])[0].get("message", {}).get("content", "")[:80]))
            status = "answered"
        except urllib.error.HTTPError as e:
            status, error = "failed", "ask failed %s %s" % (e.code, e.read().decode("utf-8", "replace")[:400])
            print(error)
            return 1
        except Exception as e:
            status, error = "failed", "ask failed %s %s" % (type(e).__name__, str(e)[:200])
            print(error)
            return 1
    finally:
        children = []
        try:
            children = psutil.Process(proc.pid).children(recursive=True)
        except psutil.NoSuchProcess:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()
        for child in children:
            try:
                child.terminate()
            except psutil.NoSuchProcess:
                pass
        write_provenance(status, error)
    text = pathlib.Path(a.log).read_text(encoding="utf-8", errors="replace")
    hits = PP_TG.findall(text)
    if not hits:
        write_provenance("failed", "pp/tg: no engine line")
        print("pp/tg: no engine line in", a.log)
        return 2
    ms, pp, gen, gms, tg = hits[-1]
    write_provenance("ok")
    print(f"RESULT pp={pp} tg={tg} prefill_ms={ms} gen_ms={gms} chars={len(prompt)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
