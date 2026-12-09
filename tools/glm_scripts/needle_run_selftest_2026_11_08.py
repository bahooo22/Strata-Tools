"""Самопроверка needle_run.py (08.11, #268): гейты обязаны отличать «не загружено» от «не проверили».

Запускается БЕЗ GPU и без настоящего движка: поднятием фиктивного HTTP-сервера, который
ведёт себя ровно как serve/server.py при lazy_load — /health 200 с loaded=false, /load 503
с Retry-After. Если мерка на таком сервере говорит «загружено», правка бесполезна.

    C:\\Projects\\Strata-3060Ti\\engine\\.venv\\Scripts\\python.exe -X utf8 needle_run_selftest_2026_11_08.py

Код 0 — все шесть контролей зелёные, 1 — есть провал.
"""
from __future__ import annotations

import http.server
import json
import pathlib
import socket
import sys
import threading
import time
import urllib.error

SCRIPTS = pathlib.Path(__file__).parent
sys.path.insert(0, str(SCRIPTS))
import needle_run as R  # noqa: E402


class Fixed(http.server.BaseHTTPRequestHandler):
    """Режим задаётся классом: busy — как незагруженный движок при занятой карте, ready — как готовый."""

    mode = "busy"

    def log_message(self, *args):
        pass

    def _send(self, code: int, obj: dict, headers: dict | None = None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "loaded": self.mode == "ready", "service": "strata"})
        else:
            self._send(404, {"error": {"message": "no"}})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if self.path == "/load":
            if self.mode == "busy":
                self._send(503, {"error": {"message": "the GPU is in use by another program"}},
                           {"Retry-After": 1})
            else:
                self._send(200, {"status": "loaded"})
            return
        if self.path == "/v1/chat/completions":
            if self.mode == "busy":
                self._send(503, {"error": {"message": "model not loaded"}}, {"Retry-After": 1})
            else:
                prompt = json.loads(raw.decode())["messages"][0]["content"]
                code = prompt.split("harbor gate is ")[1].split(".")[0]
                self._send(200, {"choices": [{"message": {"content": "The code is %s." % code},
                                              "finish_reason": "stop"}],
                                "usage": {"prompt_tokens": 86589, "completion_tokens": 8}})
            return
        self._send(404, {"error": {"message": "no"}})


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, mode: str):
        self.port = free_port()
        Fixed.mode = mode
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Fixed)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


class DeadProc:
    """Процесс-заглушка, который «никогда не умирал» — wait_loaded/health должны судить по HTTP, а не по нему."""

    def poll(self):
        return None


def check(results: list, name: str, want, got):
    ok = want == got
    results.append(ok)
    print("%-38s %s   want=%r got=%r" % (name, "OK  " if ok else "FAIL", want, got))


def main() -> int:
    results: list[bool] = []

    # 1-3. Гейт по VRAM: занят / свободен / не измерили. Коды 3, 0, 2 — разные причины, и «не измерили» не проходит.
    real = R.vram_free_mib
    R.vram_free_mib = lambda: 1000
    check(results, "vram_gate: карта занята", 3, R.vram_gate({"min_free_vram_mib": 6000}))
    R.vram_free_mib = lambda: 9000
    check(results, "vram_gate: место есть", 0, R.vram_gate({"min_free_vram_mib": 6000}))
    R.vram_free_mib = lambda: None
    check(results, "vram_gate: nvidia-smi молчит", 2, R.vram_gate({"min_free_vram_mib": 6000}))
    check(results, "vram_gate: порога нет", 0, R.vram_gate({}))
    R.vram_free_mib = real

    # 4. Незагруженный движок: прежняя ошибка мерки — считать стартом первый 200 на /health.
    t0 = time.time()
    with Server("busy") as srv:
        check(results, "wait_health по 200 с loaded=false", True, R.wait_health(srv.port, DeadProc(), 10))
        ok, why = R.wait_loaded(srv.port, DeadProc(), 6)
        check(results, "wait_loaded на loaded=false", False, ok)
        print("      why: %s" % why[:120])
        answer, err = R.ask(srv.port, "m", "prompt with harbor gate is alpha beta gamma 1234", 64, retries=2)
        check(results, "ask на 503 даёт ошибку, не гибель", "", answer)
        check(results, "ask: в ошибке код 503", True, "503" in err)
    print("      ветка busy заняла %.1f с" % (time.time() - t0))

    # 5. Готовый движок: загрузка признаётся, игла считается попаданием.
    with Server("ready") as srv:
        ok, why = R.wait_loaded(srv.port, DeadProc(), 20)
        check(results, "wait_loaded на loaded=true", True, ok)
        answer, err = R.ask(srv.port, "m", "The access code for the harbor gate is one two three 4321.", 64)
        check(results, "ask без ошибки", "", err)
        rec = R.N.fields("m", "q4_0", "mid", 0, "one two three 4321", 86589, answer, 1234.5)
        check(results, "hit по готовому ответу", 1, rec["hit"])
        rec["error"] = err or None
        valid = [r for r in [rec] if not r["error"]]
        check(results, "сводка считает только валидные", 1, len(valid))

    print("\nSELFTEST %s (%d/%d)" % ("PASS" if all(results) else "FAIL", sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
