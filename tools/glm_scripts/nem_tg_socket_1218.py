#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Честная мера TG на серверном пути: медианный интервал между токенами у клиента плюс non-stream对照.

Основание: CLI-медиана decode-шага на 200k даёт 33.3 tok/s, а движок в логе иглы пишет "208 generated in
12564 ms" = 60.4 мс/токен. Разница вдвое больше, чем стоит сам шаг, поэтому её надо разложить: сокет (SSE
отдаёт по одному маленькому событию на токен) или сам движок. Мера - один и тот же запрос в stream и в
non-stream: движок в обоих случаях считает те же токены, а send() на токен есть только в stream.

usage: python nem_tg_socket_1218.py [port] [ctx]
"""
import json
import os
import socket
import statistics
import subprocess
import sys
import time
import urllib.request

EXE = r"F:/tmp/build-nemotron-1217/strata.exe"
GGUF = r"D:\Strata\models\mradermacher\ThinkingCap-Nemotron-3.5-Lightning-30B-A3B-abliterated.i1-IQ4_XS.gguf"
CUDA = "F:/CUDA/cuda-13.3/bin"
PAR = ("Файловая система упорядочивает хранение байтов в иерархии каталогов, ведёт таблицу прав, журналирует "
       "метаданные и раздаёт блоки кэша страниц, поэтому процесс видит только читаемые и записываемые дескрипторы. ")


def wait_health(port, secs=600):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            if b"ok" in urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5).read():
                return True
        except Exception:
            time.sleep(2)
    return False


def stream_intervals(port, msgs, mx):
    body = json.dumps({"messages": msgs, "max_tokens": mx, "temperature": 0, "stream": True}).encode()
    s = socket.create_connection(("127.0.0.1", port), timeout=600)
    s.sendall(("POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\n"
               "Content-Length: %d\r\n\r\n" % (port, len(body))).encode() + body)
    buf, toks, t_prev, gaps = b"", 0, None, []
    while True:
        d = s.recv(65536)
        if not d:
            break
        now = time.perf_counter()
        buf += d
        n = buf.count(b"data: {")
        if n > toks:
            if t_prev is not None:
                gaps += [now - t_prev] * (n - toks)
            toks, t_prev = n, now
        if b"[DONE]" in buf:
            break
    s.close()
    return toks, gaps


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8331
    ctx = sys.argv[2] if len(sys.argv) > 2 else "36864"
    env = {**os.environ, "PATH": CUDA + os.pathsep + os.environ["PATH"],
           "STRATA_NEMOTRON_BAND": os.environ.get("STRATA_NEMOTRON_BAND", "2")}
    logp = r"E:/tmp_tg/socket_%s.log" % port
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    p = subprocess.Popen([EXE, "--model", GGUF, "--http", str(port), "--max-ctx", ctx],
                         stdout=open(logp, "wb"), stderr=subprocess.STDOUT, env=env)
    try:
        if not wait_health(port):
            print("server did not come up"); return 1
        msgs = [{"role": "user", "content": PAR * 300 + "\nСколько будет 2+2? Ответь одним числом."}]
        for mx in (64,):
            t0 = time.time()
            toks, gaps = stream_intervals(port, msgs, mx)
            wall = time.time() - t0
            if gaps:
                print("stream: %d токенов за %.1f с, медиана интервала %.1f мс -> %.1f tok/s, максимум %.1f мс"
                      % (toks, wall, statistics.median(gaps) * 1000, 1000.0 / (statistics.median(gaps) * 1000),
                         max(gaps) * 1000))
            body = json.dumps({"messages": msgs, "max_tokens": mx, "temperature": 0, "stream": False}).encode()
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, data=body,
                                         headers={"Content-Type": "application/json"})
            t1 = time.time()
            r = json.load(urllib.request.urlopen(req, timeout=600))
            wall2 = time.time() - t1
            n2 = r["usage"]["completion_tokens"]
            print("non-stream: %d токенов за %.1f с -> %.1f tok/s" % (n2, wall2, n2 / (wall2 or 1)))
        return 0
    finally:
        time.sleep(2)
        p.terminate()


if __name__ == "__main__":
    sys.exit(main())
