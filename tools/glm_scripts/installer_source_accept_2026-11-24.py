#!/usr/bin/env python3
"""Приёмка installer/source: setup --build, marker/hygiene и живой smoke на отдельном worktree."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.request

import psutil

DEFAULT_REPO = pathlib.Path(r"F:/tmp/installer-accept")
DEFAULT_PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
DEFAULT_SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-24_session")
DEFAULT_SOURCE_CONFIG = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/strata-qwen36-iq4_xs-kat.json")
VS_ROOT = pathlib.Path(r"F:/Program Files/Microsoft Visual Studio/18/Professional")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run_logged(name: str, argv: list[str], cwd: pathlib.Path, env: dict[str, str] | None = None,
               timeout: int | None = None) -> int:
    log = SESSION / f"installer-{name}.log"
    SESSION.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8", errors="replace") as stream:
        stream.write("argv=" + json.dumps(argv, ensure_ascii=False) + "\n")
        stream.flush()
        try:
            result = subprocess.run(argv, cwd=str(cwd), env={**os.environ, **(env or {})},
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
            rc = result.returncode
        except subprocess.TimeoutExpired:
            stream.write(f"\nTIMEOUT {timeout}s\n")
            rc = 124
    print(f"{name}: rc={rc}, log={log}", flush=True)
    return rc


def cache_value(cache: pathlib.Path, key: str) -> str:
    for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(key + ":") or line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(f"в CMakeCache нет {key}")


def gpu_barrier() -> None:
    processes = [p for p in psutil.process_iter(["name"]) if p.info["name"] == "strata.exe"]
    if processes:
        raise RuntimeError("уже запущен strata.exe; Q7/другой сервер должен быть остановлен")
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                  text=True, encoding="utf-8", errors="replace")
    used = int(re.search(r"\d+", out).group())
    free = psutil.virtual_memory().available / (1 << 30)
    print(f"барьер: VRAM={used} MiB, RAM free={free:.2f} GiB", flush=True)
    if used != 0 or free < 20:
        raise RuntimeError("барьер RAM/VRAM не пройден")


def prepare_install(repo: pathlib.Path) -> list[pathlib.Path]:
    engine = repo / "terminal/engine"
    if engine.exists():
        raise RuntimeError(f"dedicated worktree уже содержит engine: {engine}")
    return []


def source_hash(repo: pathlib.Path) -> str:
    code = "import setup, json; print(json.dumps({'src': setup.source_hash(setup.ENGINE_SOURCES), 'version': setup.source_version()}))"
    out = subprocess.check_output([str(PYTHON), "-X", "utf8", "-c", code], cwd=str(repo / "terminal"),
                                  text=True, encoding="utf-8", errors="replace")
    return json.loads(out.strip().splitlines()[-1])["src"]


def build_q36(repo: pathlib.Path) -> int:
    build = repo / "terminal/build"
    cache = build / "CMakeCache.txt"
    if not cache.exists():
        raise RuntimeError("setup --build не создал build/CMakeCache.txt")
    cmake = cache_value(cache, "CMAKE_COMMAND")
    devshell = VS_ROOT / "Common7/Tools/Microsoft.VisualStudio.DevShell.dll"
    command = (
        f'Import-Module "{devshell}"; '
        f'Enter-VsDevShell -VsInstallPath "{VS_ROOT}" -SkipAutomaticLocation '
        f'-DevCmdArguments "-arch=x64 -host_arch=x64" | Out-Null; '
        f'& "{cmake}" --build "{build}" --target strata-q36 -j 4; exit $LASTEXITCODE'
    )
    return run_logged("build-q36", ["pwsh.exe", "-NoProfile", "-Command", command], repo, timeout=1800)


def smoke(repo: pathlib.Path, port: int) -> int:
    terminal = repo / "terminal"
    cfg = json.loads(DEFAULT_SOURCE_CONFIG.read_text(encoding="utf-8"))
    cfg["exe"] = str(terminal / "engine/strata.exe")
    cfg["cwd"] = str(terminal)
    cfg["log"] = str(SESSION / "installer-smoke-engine.log")
    cfg["port"] = port
    args = cfg.get("args") or []
    if "--max-context" in args:
        args[args.index("--max-context") + 1] = "32768"
    cfg["args"] = args
    config_path = SESSION / "installer-smoke-config.json"
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log_path = SESSION / "installer-smoke-server.log"
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        process = subprocess.Popen(
            [str(PYTHON), "-X", "utf8", "-m", "serve.server", "--engine", "strata",
             "--config", str(config_path), "--port", str(port)],
            cwd=str(terminal), stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        try:
            deadline = time.time() + 900
            health = None
            while time.time() < deadline:
                if process.poll() is not None:
                    print(f"smoke: server exited rc={process.returncode}", flush=True)
                    return 1
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as response:
                        health = json.loads(response.read().decode("utf-8"))
                    break
                except Exception:
                    time.sleep(2)
            if health is None:
                print("smoke: health timeout", flush=True)
                return 1
            body = json.dumps({"model": "probe", "max_tokens": 64, "temperature": 0,
                               "reasoning_budget_tokens": 0, "reasoning_effort": "none",
                               "chat_template_kwargs": {"enable_thinking": False},
                               "messages": [{"role": "user", "content": "Ответь одним словом: работает?"}]},
                              ensure_ascii=False).encode("utf-8")
            request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=300) as response:
                answer = json.loads(response.read().decode("utf-8"))
            text = ((answer.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if not text.strip():
                print("smoke: пустой answer", flush=True)
                return 1
            (SESSION / "installer-smoke-answer.json").write_text(
                json.dumps({"health": health, "answer": text, "usage": answer.get("usage")},
                           ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"smoke: health OK, answer={text[:120]!r}", flush=True)
            return 0
        finally:
            try:
                parent = psutil.Process(process.pid)
                children = parent.children(recursive=True)
                parent.terminate()
                try:
                    parent.wait(timeout=10)
                except psutil.TimeoutExpired:
                    parent.kill()
                for child in children:
                    if child.is_running():
                        child.terminate()
            except psutil.NoSuchProcess:
                pass


def main() -> int:
    global SESSION, PYTHON
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=pathlib.Path, default=DEFAULT_REPO)
    parser.add_argument("--python", type=pathlib.Path, default=DEFAULT_PYTHON)
    parser.add_argument("--session", type=pathlib.Path, default=DEFAULT_SESSION)
    parser.add_argument("--port", type=int, default=8195)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    SESSION = args.session.resolve()
    PYTHON = args.python.resolve()
    repo = args.repo.resolve()
    SESSION.mkdir(parents=True, exist_ok=True)
    report: dict = {"repo": str(repo), "head": subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(), "steps": []}
    created: list[pathlib.Path] = []
    try:
        gpu_barrier()
        rc = run_logged("setup-check", [str(PYTHON), "-X", "utf8", "setup.py", "--check"], repo / "terminal")
        report["steps"].append({"name": "setup-check", "rc": rc})
        if rc != 0:
            return rc
        if not args.skip_build:
            created = prepare_install(repo)
            before = None
            rc = run_logged("setup-family-build", [str(PYTHON), "-X", "utf8", "setup.py",
                            "--family", "qwen36", "--model", "IQ4_XS-KAT",
                            "--gguf-dir", "D:/Strata/models/katcoder", "--data-dir", "F:/tmp/installer-data",
                            "--context", "32768", "--build", "--no-start", "--yes", "--mtp", "off", "--vision", "no"],
                            repo / "terminal", env={"STRATA_UPDATE_PULLED": "1"}, timeout=3600)
            report["steps"].append({"name": "setup-family-build", "rc": rc, "before_sha256": before,
                                    "after_sha256": sha256(repo / "terminal/engine/strata.exe")})
            if rc != 0:
                return rc
            for path in created:
                path.unlink(missing_ok=True)
            created.clear()
            expected = source_hash(repo)
            meta = json.loads((repo / "terminal/engine/BUILD.json").read_text(encoding="utf-8"))
            if meta.get("source") != "local" or meta.get("src") != expected or 86 not in meta.get("archs", []):
                raise RuntimeError(f"BUILD.json не подтверждает свежую local/sm86 сборку: {meta}")
            report["build"] = {"expected_src": expected, "meta": meta}
            rc = build_q36(repo)
            report["steps"].append({"name": "build-q36", "rc": rc})
            if rc != 0:
                return rc
            shutil.copy2(repo / "terminal/build/strata-q36.exe", repo / "terminal/engine/strata-q36.exe")
        status = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain"], text=True).strip()
        if status:
            raise RuntimeError(f"worktree грязный перед hygiene:\n{status}")
        hygiene = SESSION / "installer-hygiene.json"
        rc = run_logged("hygiene", [str(PYTHON), "-X", "utf8",
                       str(pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/pin_build_hygiene_2026-11-19.py")),
                       "--repo", str(repo), "--builddir", str(repo / "terminal/build"), "--out", str(hygiene)], repo)
        report["steps"].append({"name": "hygiene", "rc": rc})
        if rc != 0:
            return rc
        markers = SESSION / "installer-patch-markers.json"
        rc = run_logged("markers", [str(PYTHON), "-X", "utf8",
                       str(repo / "tools/packaging/kit/ci/patch_markers.py"), "--engine", "strata",
                       "--bin", str(repo / "terminal/build/strata-q36.exe"), "--bin", str(repo / "terminal/build/strata.exe"),
                       "--out", str(markers)], repo)
        report["steps"].append({"name": "markers", "rc": rc})
        if rc != 0:
            return rc
        marker_data = json.loads(markers.read_text(encoding="utf-8"))
        if marker_data["markers_found"] != marker_data["markers_total"]:
            raise RuntimeError("marker-gate не полон")
        gpu_barrier()
        rc = smoke(repo, args.port)
        report["steps"].append({"name": "smoke", "rc": rc})
        report["verdict"] = "OK" if rc == 0 else "FAIL"
        return rc
    except Exception as exc:
        report["verdict"] = f"FAIL: {type(exc).__name__}: {exc}"
        print(report["verdict"], flush=True)
        return 1
    finally:
        for path in created:
            path.unlink(missing_ok=True)
        (SESSION / "installer-source-summary.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
