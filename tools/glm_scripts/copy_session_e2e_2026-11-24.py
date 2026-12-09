"""copy_session_e2e_2026-11-24.py — e2e-проверка переноса KV между сессиями (R6 A14 этапа 0).

Идея: при --batch 2 сервер держит две сессии; вторая (админ-слот) может принять чужой префикс
(hand-over) через copy_session. Если перенос KV потерян/испорчен, ответ во второй сессии на том же
контексте разойдётся с ответом в первой (temperature 0, одинаковый промпт).

Шаги:
  1) serve с --batch 2, read_windows, kv q4_0 (по умолчанию), порт;
  2) запрос A: промпт P (из master.txt) -> ответ a1 (greedy);
  3) «парковка»: другой короткий промпт между запросами;
  4) запрос B: тот же P -> ответ b1; движок должен перенести/переиспользовать сессию по префиксу.
  5) сравнение a1 == b1; печать вердикта.
Прогоны — за side-чатом; скрипт только запускает и сравнивает.

    python copy_session_e2e_2026-11-24.py --exe F:/tmp/.../strata-q36.exe --model D:/...gguf \
        --master E:/tmp/master.txt --chars 40000 --port 8187 [--kv q4_0] [--fdec 0]
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

import psutil

HERE = pathlib.Path(__file__).parent


def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(HERE / name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


L = None


def wait_health(port, proc, timeout_s):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(3)
    return False


PY = str(pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe"))


def ask(port, prompt, max_tokens=64, timeout=900):
    body = json.dumps({"model": "probe", "max_tokens": max_tokens, "temperature": 0,
                       "reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False},
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ans = json.loads(r.read().decode("utf-8", "replace"))
    return ((ans.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/sync0218-build-strata/strata-q36.exe")
    ap.add_argument("--model", required=True)
    ap.add_argument("--master", default=r"E:/tmp/master.txt")
    ap.add_argument("--chars", type=int, default=40000)
    ap.add_argument("--port", type=int, default=8187)
    ap.add_argument("--kv", default="q4_0")
    ap.add_argument("--fdec", type=int, default=0)
    ap.add_argument("--ctx", type=int, default=65536)
    ap.add_argument("--log", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-23_session/copy-session-e2e.log")
    a = ap.parse_args()
    global L
    L = load("serve_launcher_2026-11-19.py")
    prompt = pathlib.Path(a.master).read_text(encoding="utf-8", errors="replace")[: a.chars]
    env = {"STRATA_Q36_FDEC": "1"} if a.fdec else {}
    args_extra = ["--super-chunk", "8", "--fa", "-2", "--fa-tile", "4", "--mtp", "0",
                  "--prefill", "2048", "--vram-reserve-mib", "512", "--kv-type", a.kv]
    if a.fdec:
        args_extra += ["--fdec", "1"]
    cfg = L.profile(a.exe, pathlib.Path(a.model), a.port, a.log, args_extra=args_extra, att_mb=256, ctx=a.ctx)
    cfg["args"] = cfg["args"] + ["--batch", "2", "--read-windows", "1"]
    c = pathlib.Path(__import__("tempfile").gettempdir()) / f"copy-session-{a.port}.json"
    c.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    fh = open(a.log, "w", encoding="utf-8", errors="replace")
    p = subprocess.Popen([PY, "-m", "serve.server", "--engine", "strata", "--config", str(c), "--port", str(a.port)],
                         cwd=str(L.CWD), stdout=fh, stderr=subprocess.STDOUT, env={**__import__("os").environ, **env})
    try:
        if not wait_health(a.port, p, 900):
            print("health: no answer"); return 2
        a1 = ask(a.port, prompt + "\nReply with one word.")
        _ = ask(a.port, "Say ok.", max_tokens=8)        # другой слот между одинаковыми префиксами
        b1 = ask(a.port, prompt + "\nReply with one word.")
        same = bool(a1.strip()) and a1.strip() == b1.strip()
        print(f"A={a1.strip()[:60]!r} B={b1.strip()[:60]!r} equal={same}")
        return 0 if same else 3
    finally:
        children = []
        try:
            children = psutil.Process(p.pid).children(recursive=True)
        except psutil.NoSuchProcess:
            pass
        p.terminate()
        try:
            p.wait(timeout=30)
        except Exception:
            p.kill()
        for child in children:
            try:
                child.terminate()
            except psutil.NoSuchProcess:
                pass


if __name__ == "__main__":
    sys.exit(main())
