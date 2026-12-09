"""Разбирает не-стрим ответ: шлюз против бэкенда напрямую, сырые тела.

Нужно отличить «шлюз ломает ответ» от «бэкенд отдаёт choices=null» и от «мой парсер слепой»:
печатает и код, и первые байты тела без интерпретации.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

MSG = {"model": "kat-iq4xs-64k-strata",
       "messages": [{"role": "user", "content": "Reply with the single word: done"}],
       "stream": False, "temperature": 0, "max_tokens": 8}
MSG2 = dict(MSG, model="kat-iq4xs-64k")


def raw(url: str, body: dict) -> None:
    data = json.dumps(body).encode()
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=600) as resp:
            b = resp.read().decode("utf-8", "replace")
            print(f"\n{url} -> {resp.status}, {len(b)} байт")
            print(b[:1200])
            try:
                d = json.loads(b)
                print("ключи:", sorted(d.keys()))
                print("choices:", json.dumps(d.get("choices"), ensure_ascii=False)[:400])
                print("timings есть:", bool(d.get("timings")))
            except Exception as e:  # noqa: BLE001
                print("json не разобран:", type(e).__name__, e)
    except urllib.error.HTTPError as e:
        print(f"\n{url} -> HTTP {e.code}: {(e.read() or b'').decode('utf-8','replace')[:600]}")


print("== /stats без session ==")
try:
    with urllib.request.urlopen("http://127.0.0.1:8083/stats", timeout=10) as resp:
        print(resp.status, resp.read()[:200])
except urllib.error.HTTPError as e:
    print("HTTP", e.code, (e.read() or b"").decode("utf-8", "replace")[:200])
print("== /stats со session=1 ==")
with urllib.request.urlopen("http://127.0.0.1:8083/stats?session=1", timeout=10) as resp:
    print(resp.status, resp.read().decode("utf-8", "replace")[:600])

raw("http://127.0.0.1:8083/v1/chat/completions", MSG)
raw("http://127.0.0.1:8082/v1/chat/completions", MSG2)
