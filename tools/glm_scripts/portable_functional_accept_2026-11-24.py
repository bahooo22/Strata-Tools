#!/usr/bin/env python3
"""Функциональная приёмка Portable на G:/Strata без копирования моделей."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

import psutil

for stream in (sys.stdout, sys.stderr):
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8")


def run(argv: list[str], cwd: pathlib.Path, log: pathlib.Path, timeout: int = 600,
        stdin: str | None = None, env: dict | None = None) -> dict:
    proc = subprocess.run(argv, cwd=cwd, input=stdin, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env)
    log.write_text(proc.stdout + proc.stderr, encoding="utf-8", newline="\n")
    return {"argv": argv, "rc": proc.returncode, "log": str(log), "tail": (proc.stdout + proc.stderr)[-2000:]}


def http(port: int, path: str, body: dict | None = None, headers: dict | None = None, timeout: int = 900) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                     headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"raw": raw[:2000]}
        return exc.code, payload


def wait_health(port: int, proc: subprocess.Popen, timeout: int) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            status, _ = http(port, "/health", timeout=5)
            if status == 200:
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def stop_tree(proc: subprocess.Popen) -> None:
    children = []
    try:
        children = psutil.Process(proc.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        pass
    proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)
    for child in children:
        try:
            child.terminate()
        except psutil.NoSuchProcess:
            pass


def portable_processes(kit: pathlib.Path) -> list[psutil.Process]:
    bin_dir = str((kit / "bin").resolve()).lower()
    found = []
    for proc in psutil.process_iter(["name", "exe"]):
        name = (proc.info["name"] or "").lower()
        exe = str(proc.info["exe"] or "").lower()
        if name in {"strata", "strata-q36"} and exe.startswith(bin_dir):
            found.append(proc)
    return found


def stop_portable(kit: pathlib.Path) -> None:
    for proc in portable_processes(kit):
        try:
            proc.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(portable_processes(kit), timeout=30)
    for proc in alive:
        try:
            proc.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(alive, timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description="Portable functional acceptance")
    parser.add_argument("--kit", type=pathlib.Path, default=pathlib.Path(r"G:/Strata"))
    parser.add_argument("--model", required=True)
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--store", type=pathlib.Path, required=True)
    parser.add_argument("--port", type=int, default=18180)
    parser.add_argument("--smoke-script", type=pathlib.Path,
                        default=pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/tools/packaging/kit/ci/smoke_kit.ps1"))
    parser.add_argument("--skip-dryrun", action="store_true")
    args = parser.parse_args()
    args.store.mkdir(parents=True, exist_ok=True)
    kit = args.kit.resolve()
    python = kit / "kit/runtime/python/python.exe"
    engine = kit / "bin/strata-q36.exe"
    server = kit / "kit/serve/server.py"
    for path in (python, engine, server, kit / "START.bat"):
        if not path.is_file():
            raise RuntimeError(f"нет обязательного файла Portable: {path}")

    rows = []
    if not args.skip_dryrun:
        start = run(["cmd.exe", "/c", "START.bat", str(args.model), "-DryRun", "-Yes", "-Engine", "strata"],
                    kit, args.store / "portable-start-dryrun.log", stdin="\n")
        rows.append({"name": "start-dryrun", **start})
    smoke_work = args.store / f"portable-smoke-work-{int(time.time())}"
    smoke = run(["pwsh", "-NoLogo", "-NoProfile", "-File", str(args.smoke_script),
                 "-KitDir", str(kit), "-Strata", "real", "-StrataModel", str(args.model),
                 "-StrataTokenizer", str(args.tokenizer), "-PortStart", str(args.port), "-PortCount", "1",
                 "-WorkDir", str(smoke_work), "-KeepLogs"],
                kit, args.store / "portable-smoke.log", timeout=1200)
    rows.append({"name": "smoke-real", **smoke})

    config = {
        "exe": str(engine), "cwd": str(kit), "args": ["--native", str(args.model), "--max-context", "32768", "--mtp", "0"],
        "tokenizer": str(args.tokenizer), "model_name": "portable", "host": "127.0.0.1", "port": args.port,
        "log": str(args.store / "portable-engine.log"), "lazy_load": False, "api_monitor": True,
    }
    config_path = args.store / "portable-server.json"
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    server_log = (args.store / "portable-server.log").open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([str(python), "-m", "serve.server", "--engine", "strata", "--config", str(config_path),
                             "--host", "127.0.0.1", "--port", str(args.port), "--no-api-key"],
                            cwd=kit / "kit", stdout=server_log, stderr=subprocess.STDOUT,
                            env={**os.environ, "PYTHONUTF8": "1"})
    try:
        if not wait_health(args.port, proc, 1200):
            raise RuntimeError("Portable server не ответил /health")
        prompt = "Ответь одним словом: работает?"
        body = {"model": "portable", "max_tokens": 64, "temperature": 0, "reasoning_effort": "none",
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "user", "content": prompt}]}
        status, answer = http(args.port, "/v1/chat/completions", body)
        text = ((answer.get("choices") or [{}])[0].get("message") or {}).get("content", "") if status == 200 else ""
        rows.append({"name": "openai", "rc": 0 if status == 200 and text.strip() else 1,
                     "status": status, "answer": text.strip()[:200]})
        anthropic_body = {"model": "portable", "max_tokens": 64, "temperature": 0,
                          "thinking": {"type": "disabled"},
                          "messages": [{"role": "user", "content": prompt}]}
        status, answer = http(args.port, "/v1/messages", anthropic_body,
                              {"anthropic-version": "2023-06-01"})
        parts = answer.get("content") or [] if status == 200 else []
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
        rows.append({"name": "anthropic", "rc": 0 if status == 200 and text.strip() else 1,
                     "status": status, "answer": text.strip()[:200]})
        url = f"http://127.0.0.1:{args.port}"
        cli_base = [str(python), "-c", "from strata_cli.cli import main; raise SystemExit(main())"]
        cli_env = {**os.environ, "PYTHONPATH": str(kit / "kit/vendor/cp312") + os.pathsep + str(kit / "kit/vendor/py3-none-any")}
        commands = [
            ("connect", cli_base + ["connect", "opencode", "--check", "--url", url, "--model", "portable", "--output", "json"]),
            ("logs", cli_base + ["logs", "--url", url, "--output", "json"]),
            ("monitor", cli_base + ["monitor", "--once", "--url", url, "--output", "json"]),
        ]
        for name, argv in commands:
            result = run(argv, kit / "kit", args.store / f"portable-{name}.log", timeout=600, env=cli_env)
            rows.append({"name": name, **result})
    finally:
        stop_tree(proc)
        stop_portable(kit)
        server_log.close()
    time.sleep(2)
    remaining = [p.name() for p in portable_processes(kit)]
    try:
        status, _ = http(args.port, "/health", timeout=5)
    except Exception:
        status = 0
    rows.append({"name": "stop", "rc": 0 if not remaining and status == 0 else 1,
                 "remaining": remaining, "healthStatus": status})
    failed = [row["name"] for row in rows if row.get("rc") != 0]
    summary = {"status": "ok" if not failed else "failed", "kit": str(kit), "model": str(args.model),
               "port": args.port, "rows": rows, "failed": failed}
    path = args.store / "portable-functional-summary.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": summary["status"], "failed": failed, "summary": str(path)}, ensure_ascii=False))
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
