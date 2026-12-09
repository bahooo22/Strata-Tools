"""Зонд конца стрима: читает SSE живого бэкенда Страты так же, как фасад, и говорит,
что именно происходит после служебного кадра [DONE] — чистый EOF или исключение.

Нужно, чтобы понять, из какой ветки server.py вырос ложный stopped у штатного ответа:
из except (OSError, http.client.HTTPException) или из пост-проверки saw_done.
"""
from __future__ import annotations

import http.client
import json
import urllib.request

URL = "http://127.0.0.1:8082/v1/chat/completions"


def probe(label: str, prompt: str, max_tokens: int) -> None:
    payload = {
        "model": "kat-iq4xs-64k",
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    upstream = urllib.request.urlopen(req, timeout=600)
    saw_done = False
    lines = 0
    chars = 0
    err = None
    try:
        for raw in upstream:
            lines += 1
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                saw_done = True
                continue
            try:
                obj = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            delta = ((obj.get("choices") or [{}])[0].get("delta") or {})
            chars += len(delta.get("content") or "")
    except (OSError, http.client.HTTPException) as e:
        err = f"{type(e).__name__}: {e}"
    finally:
        upstream.close()
    print(f"[{label}] строк={lines} символов={chars} кадр-DONE={saw_done} "
          f"исключение={'нет' if err is None else err}")
    print(f"[{label}] пометка как раньше={bool(err) or not saw_done} "
          f"пометка после фикса={not saw_done}")


if __name__ == "__main__":
    probe("short", "Reply with the single word: done", 8)
