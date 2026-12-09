"""Снимает состояние боевого/тестового стенда: шлюз 8083, бэкенд Страты 8082, llama 8081.

Замер печатает /health, /props и /v1/models по каждому порту, а также список моделей,
который шлюз отдаёт клиентам, -- это проверка, что запуск из панели профиля действительно
поднял бэкенд и шлюз его видит.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

GW = 8083
PORTS = {"gateway": GW, "strata": 8082, "llama": 8081}


def get(port: int, path: str, timeout: int = 8) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
            return r.status, r.read(6000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"").decode("utf-8", "replace")[:300]
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}"


def main() -> int:
    wait = 0
    if "--wait" in sys.argv:
        wait = int(sys.argv[sys.argv.index("--wait") + 1])
    deadline = time.time() + wait
    while True:
        code, body = get(8082, "/health")
        if code == 200 and "ok" in body.lower():
            break
        if time.time() >= deadline:
            break
        time.sleep(5)
    for name, port in PORTS.items():
        for path in ("/health", "/props", "/v1/models"):
            code, body = get(port, path)
            if path == "/props":
                try:
                    d = json.loads(body)
                    body = json.dumps({k: d.get(k) for k in ("n_ctx", "model", "assistant_mode", "use_mlock")})
                except Exception:  # noqa: BLE001
                    body = body[:200]
            print(f"[{name}:{port}] {code:>4} {path} :: {body[:260].replace(chr(10), ' ')}")
    code, body = get(GW, "/v1/models")
    print(f"\n[ gateway ] {code} /v1/models :: {body[:600]}")
    code, body = get(GW, "/admin/api/state")
    print(f"[ gateway ] {code} /admin/api/state :: {body[:600]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
