"""Поднимает бэкенд через gateway (admin API) и ждёт, пока модель ответит через фасад.

Нужен для живой приёмки стрима: фасад сам запускает профиль и сам держит процесс,
поэтому проверка идёт тем же путём, которым пользуется кнопка «запустить» в админке.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

GW = "http://127.0.0.1:8083"


def post(path: str, body: dict, timeout: int = 1800) -> tuple[int, str]:
    r = urllib.request.Request(GW + path, data=json.dumps(body).encode(),
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"").decode("utf-8", "replace")


def get(path: str, timeout: int = 20) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(GW + path, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"").decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}"


def main() -> int:
    slug = sys.argv[1] if len(sys.argv) > 1 else "strata-kat-iq4xs-64k"
    t0 = time.perf_counter()
    code, body = post("/admin/api/launch", {"slug": slug})
    print(f"launch {slug}: HTTP {code} за {time.perf_counter() - t0:.1f} с :: {body[:300]}")
    if code != 200:
        return 1
    code, body = get("/v1/models")
    print(f"models: HTTP {code} :: {body[:300]}")
    return 0 if code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
