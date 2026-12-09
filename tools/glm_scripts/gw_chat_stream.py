"""Живая приёмка стрима через gateway: TTFT по первому дельта-кадру, чаны, timings, обрыв по abort.

Идентичность сессии в шлюзе строится по клиентскому массиву сообщений, поэтому запрос
отправляется ровно с тем user/assistant-массивом, который шлёт фронт.

Мерка читает SSE построчно, а не телом целиком: иначе first_delta_s совпадало бы со wall_s,
и TTFT нельзя было бы отделить от времени всей генерации.
"""
from __future__ import annotations

import json
import socket
import time
import urllib.request

GW = "http://127.0.0.1:8083"
MODEL = "kat-iq4xs-64k-strata"


def req(path: str, body: dict | None = None, timeout: int = 1800) -> tuple[int, str]:
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(GW + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def sessions() -> list:
    """Фасад отдаёт {"data": [...]}; ключ "sessions" — на случай другого формата ответа."""
    _, body = req("/v1/sessions")
    data = json.loads(body)
    if isinstance(data, list):
        return data
    return data.get("data") or data.get("sessions") or []


def sid_of(item) -> object:
    return item.get("session", item.get("id")) if isinstance(item, dict) else item


def stream_round(label: str, prompt: str, max_tokens: int,
                 cut_after_events: int | None = None) -> dict:
    """cut_after_events: оборвать клиентом после N кадров — проверка пометки в ленте."""
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    data = json.dumps(body).encode()
    r = urllib.request.Request(GW + "/v1/chat/completions", data=data,
                               headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
    t0 = time.perf_counter()
    t_first_byte = None
    t_first_delta = None
    events = 0
    deltas = 0
    texts: list[str] = []
    thinks: list[str] = []
    finish = None
    timings = None
    saw_done = False
    saw_stopped = False
    aborted = False
    with urllib.request.urlopen(r, timeout=1800) as resp:
        for raw in resp:
            if t_first_byte is None:
                t_first_byte = time.perf_counter() - t0
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                saw_done = True
                break
            try:
                d = json.loads(payload)
            except json.JSONDecodeError:
                continue
            events += 1
            if d.get("gateway_stopped"):
                saw_stopped = True
            ch = d.get("choices", [{}])[0]
            delta = ch.get("delta", {}) or {}
            if delta.get("content") or delta.get("reasoning_content"):
                if t_first_delta is None:
                    t_first_delta = time.perf_counter() - t0
            if delta.get("content"):
                deltas += 1
                texts.append(delta["content"])
            if delta.get("reasoning_content"):
                thinks.append(delta["reasoning_content"])
            if d.get("timings"):
                timings = d["timings"]
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
            if cut_after_events is not None and events >= cut_after_events:
                resp.close()
                aborted = True
                break
    out = {
        "label": label,
        "wall_s": round(time.perf_counter() - t0, 2),
        "first_byte_s": round(t_first_byte, 3) if t_first_byte else None,
        "first_delta_s": round(t_first_delta, 3) if t_first_delta else None,
        "events": events,
        "deltas": deltas,
        "sse_done": saw_done,
        "gateway_stopped": saw_stopped,
        "client_aborted": aborted,
        "finish": finish,
        "chars": sum(len(x) for x in texts),
        "reasoning_chars": sum(len(x) for x in thinks),
        "head": "".join(texts)[:120],
        "timings": timings,
    }
    print(f"[{label}] {json.dumps(out, ensure_ascii=False)[:900]}", flush=True)
    return out


def abort_round(label: str, prompt: str, cut_s: float) -> dict:
    """Обрываем поток на cut_s секунде: шлюз обязан закрыть соединение без зависания."""
    body = {
        "model": MODEL, "messages": [{"role": "user", "content": prompt}],
        "stream": True, "temperature": 0,
    }
    data = json.dumps(body).encode()
    host, port = GW.split("//")[1].split(":")
    s = socket.create_connection((host, int(port)))
    s.sendall(
        f"POST /v1/chat/completions HTTP/1.1\r\nHost: {host}:{port}\r\n"
        f"Content-Type: application/json\r\nAccept: text/event-stream\r\n"
        f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode() + data)
    t0 = time.perf_counter()
    got = b""
    s.settimeout(2)
    try:
        while time.perf_counter() - t0 < cut_s:
            got += s.recv(65536)
    except socket.timeout:
        pass
    finally:
        s.close()
    print(f"[{label}] закрыто на {cut_s} с: {len(got)} байт, {got.count(b'data:')} событий, "
          f"пометка шлюза: {b'gateway_stopped' in got}, последнее: {got[-160:]!r}", flush=True)
    return {"label": label, "bytes": len(got), "events": got.count(b"data:"),
            "gateway_stopped_frame_seen_by_client": b"gateway_stopped" in got}


def tape_rows(last: int = 12) -> list[dict]:
    """Что реально лежит в ленте: роль, длина, пометка stopped, есть ли размышление."""
    out = []
    for item in sessions():
        sid = sid_of(item)
        _, hist = req(f"/v1/history?session={sid}")
        data = json.loads(hist)
        # фасад отдаёт {"session": N, "messages": [...]}: по словарю нельзя итерироваться напрямую
        messages = data.get("messages") if isinstance(data, dict) else data
        for m in messages or []:
            out.append({"session": sid, "role": m.get("role"),
                        "chars": len(m.get("content") or ""),
                        "reasoning_chars": len(m.get("reasoning_content") or ""),
                        "stopped": m.get("stopped")})
    print(f"== лента (последние {last} из {len(out)}) ==",
          json.dumps(out[-last:], ensure_ascii=False), flush=True)
    return out


def main() -> int:
    print("== health ==")
    print(req("/health")[1][:200])
    print("== раунд 1: короткий вопрос, стрим целиком ==")
    r1 = stream_round("stream-full", "Ones to ten, comma separated, nothing else.", 64)
    print("== раунд 2: не-стрим, timings ==")
    r2 = None
    try:
        code, body = req("/v1/chat/completions", {
            "model": MODEL, "messages": [{"role": "user", "content": "Reply with the single word: done"}],
            "stream": False, "temperature": 0, "max_tokens": 8})
        d = json.loads(body)
        msg = d.get("choices", [{}])[0].get("message", {})
        r2 = {"code": code, "content": (msg.get("content") or "")[:80],
              "reasoning_chars": len(msg.get("reasoning_content") or ""),
              "timings": d.get("timings")}
        print("[nostream] " + json.dumps(r2, ensure_ascii=False)[:700])
    except Exception as e:  # noqa: BLE001
        print("[nostream] отказ:", type(e).__name__, e)
    print("== раунд 3: обрыв на 6 с (сырой сокет) ==")
    r3 = abort_round("abort-6s", "Write 400 words about rivers.", 6.0)
    print("== раунд 4: обрыв клиентом на 3 кадре (пометка в ленте) ==")
    r4 = stream_round("abort-3frames", "Write 400 words about lakes.", 512, cut_after_events=3)
    time.sleep(2.0)
    tape = tape_rows()
    print("== статистика последней сессии ==")
    print(req(f"/stats?session={sid_of(sessions()[-1])}")[1][:600])
    json.dump({"stream": r1, "nostream": r2, "abort_raw": r3, "abort_client": r4, "tape": tape},
              open(r"E:\tmp\gw-ui-chat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
