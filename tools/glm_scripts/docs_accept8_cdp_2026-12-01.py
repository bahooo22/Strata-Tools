"""CDP-приёмка docs-витрины на file:// без HTTP-сервера и без node.

Минимальный WebSocket-транспорт (RFC 6455) поверх сокета: Edge поднимается
--headless --remote-debugging-port, мы берём ws-адрес цели из /json/list, ставим
реальный вьюпорт Emulation.setDeviceMetricsOverride, грузим file://-страницу и
выполняем page-сценарий (Runtime.evaluate, awaitPromise). Собираем сетевые запросы
и исключения страницы.

Вызов:
    python -X utf8 docs_accept8_cdp_2026-12-01.py                # три ширины
    python -X utf8 docs_accept8_cdp_2026-12-01.py --widths 1440  # одна ширина
Результат: glm/2026-12-01_session/docs-acceptance/s5-browser-8points.json
"""
import argparse
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
URL = "file:///C:/Projects/Strata-3060Ti/docs/index.html"
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_JS = os.path.join(HERE, "docs_accept8_page_2026-12-01.js")
OUT_JSON = os.path.expandvars(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-01_session/docs-acceptance/s5-browser-8points.json")


class Ws:
    """Клиент WebSocket без зависимостей: рукопожатие, маскированные текстовые кадры."""

    def __init__(self, host, port, path, timeout=240):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.s.sendall(req.encode())
        while b"\r\n\r\n" not in self.buf:
            self.buf += self.s.recv(4096)
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b"101" not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("рукопожатие WebSocket не 101: " + head.decode(errors="replace")[:200])

    def send_text(self, text):
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        n = len(payload)
        if n < 126:
            hdr = struct.pack("!BB", 0x81, 0x80 | n)
        elif n < 65536:
            hdr = struct.pack("!BBH", 0x81, 0x80 | 126, n)
        else:
            hdr = struct.pack("!BBQ", 0x81, 0x80 | 127, n)
        self.s.sendall(hdr + mask + masked)

    def _need(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise RuntimeError("соединение CDP закрыто")
            self.buf += chunk

    def recv_frame(self):
        self._need(2)
        b1, b2 = self.buf[0], self.buf[1]
        ln, off = b2 & 0x7F, 2
        if ln == 126:
            self._need(4)
            ln = struct.unpack("!H", self.buf[2:4])[0]
            off = 4
        elif ln == 127:
            self._need(10)
            ln = struct.unpack("!Q", self.buf[2:10])[0]
            off = 10
        self._need(off + ln)
        data = self.buf[off:off + ln]
        self.buf = self.buf[off + ln:]
        return b1 & 0x0F, data

    def call(self, method, params=None, timeout=240):
        self.id += 1
        mine = self.id
        self.send_text(json.dumps({"id": mine, "method": method, "params": params or {}}))
        self.s.settimeout(timeout)
        while True:
            op, data = self.recv_frame()
            if op == 8:
                raise RuntimeError("CDP закрыл соединение")
            if op in (9,):
                continue
            msg = json.loads(data.decode("utf-8"))
            if msg.get("id") == mine:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
            self.events.append(msg)


def start_edge(port, profile):
    args = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run",
            f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
            "--allow-file-access-from-files", "about:blank"]
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            return p
        except Exception:
            time.sleep(0.5)
    p.kill()
    raise RuntimeError("Edge не поднял порт " + str(port))


def connect(port, timeout=240):
    for _ in range(40):
        tg = [t for t in requests.get(f"http://127.0.0.1:{port}/json/list", timeout=3).json()
              if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        if tg:
            wsurl = tg[0]["webSocketDebuggerUrl"]
            hostport, path = wsurl.split("//", 1)[1].split("/", 1)
            host, port_s = hostport.split(":")
            w = Ws(host, int(port_s), "/" + path, timeout)
            w.id = 0
            w.events = []
            return w
        time.sleep(0.5)
    raise RuntimeError("target page не появился")


def trusted_enter(w):
    """Доверенный Enter на сфокусированном чипе тем статьи: только CDP Input даёт
    нативное событие, синтетический KeyboardEvent не запускает default кнопки."""
    focus = w.call("Runtime.evaluate", {"expression": """
        (async function(){
         function visCards(){return Array.prototype.filter.call(document.querySelectorAll('#list .card'),
             function(c){return c.offsetParent!==null;});}
         function chip(){return Array.prototype.slice.call(document.querySelectorAll('.viewer-tags .tchip'))
             .filter(function(c){return c.offsetParent!==null;})[0] || null;}
         async function waitChip(ms){var t=Date.now()+ms; while(Date.now()<t){ if(chip()) return chip();
             await new Promise(function(r){setTimeout(r,250);}); } return chip();}
         var c = chip();
         if (!c) {
           var t = (window.STRATA_DOCS || []).filter(function (d) { return (d.tags || []).length >= 4 && d.path; })[0];
           if (t) location.hash = "#doc/" + encodeURIComponent(t.path);
           c = await waitChip(9000);
         }
         if (!c) { location.hash = "#all"; await waitChip(1500);
           var card = visCards()[0];
           if (card) (card.querySelector('.card-title') || card).click();
           c = await waitChip(9000); }
         if (!c) return JSON.stringify({err:'no-visible-chip', cards: visCards().length, hash: location.hash.slice(0,60)});
         c.focus();
         var h1 = document.querySelector('.viewer h1, #viewer h1, h2.viewer-title');
         return JSON.stringify({focused: document.activeElement===c, label:c.textContent.trim(),
            title: h1 ? h1.textContent.trim().slice(0,50) : null,
            chips: Array.prototype.slice.call(document.querySelectorAll('.viewer-tags .tchip')).length,
            beforeHash: location.hash.slice(0,90)});
        })()
    """, "awaitPromise": True, "returnByValue": True})
    base = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13}
    w.call("Input.dispatchKeyEvent", dict(base, type="rawKeyDown"))
    w.call("Input.dispatchKeyEvent", dict(base, type="char", text="\r"))
    w.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))
    time.sleep(1.2)
    after = w.call("Runtime.evaluate", {"expression": """
        (function(){return JSON.stringify({hash: location.hash.slice(0,90),
            viewerPresent: !!document.querySelector('#viewer, .viewer'),
            viewerTitle: (function(){var h=document.querySelector('#viewer .viewer-body h1, .viewer h1');
                 return h ? h.textContent.trim().slice(0,50) : null;})(),
            viewerTagsRow: !!document.querySelector('.viewer-tags'),
            active: document.querySelectorAll('.sphere-tag.on').length,
            vis: Array.prototype.filter.call(document.querySelectorAll('#list .card'),
                 function(c){return c.offsetParent!==null;}).length});})()
    """, "returnByValue": True})

    def parse(x):
        raw = x.get("result", {}).get("value")
        try:
            return json.loads(raw)
        except Exception:
            return raw
    return {"before": parse(focus), "after": parse(after)}


def measure(width, height, port, page_js=None, motion=None, init_js=None, keytest=False):
    page_js = page_js or PAGE_JS
    profile = os.path.expandvars(rf"E:\tmp\edge8_{port}")
    os.makedirs(profile, exist_ok=True)
    proc = start_edge(port, profile)
    try:
        w = connect(port)
        w.call("Page.enable")
        w.call("Network.enable")
        if init_js:
            w.call("Page.addScriptToEvaluateOnNewDocument",
                   {"source": open(init_js, encoding="utf-8").read()})
        w.call("Emulation.setDeviceMetricsOverride",
               {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 700})
        if motion:
            w.call("Emulation.setEmulatedMedia",
                   {"features": [{"name": "prefers-reduced-motion", "value": motion}]})
        w.call("Page.navigate", {"url": URL})
        deadline = time.time() + 60
        ready = False
        while time.time() < deadline:
            try:
                r = w.call("Runtime.evaluate",
                           {"expression": "!!(window.STRATA_DOCS && document.querySelector('#list'))",
                            "returnByValue": True}, timeout=20)
                if r.get("result", {}).get("value"):
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(1)
        if not ready:
            raise RuntimeError("витрина не инициализировалась за 60 с")
        time.sleep(2)
        ev = w.call("Runtime.evaluate",
                    {"expression": open(page_js, encoding="utf-8").read(),
                     "awaitPromise": True, "returnByValue": True, "timeout": 220000}, timeout=240)
        value = ev.get("result", {}).get("value")
        parsed = json.loads(value) if isinstance(value, str) else value
        if keytest:
            kt = trusted_enter(w)
            if isinstance(parsed, dict):
                parsed["keytest"] = kt
        page_errors = [e["params"].get("exceptionDetails", {}) for e in w.events
                       if e.get("method") == "Runtime.exceptionThrown"]
        reqs = [e["params"]["request"]["url"] for e in w.events
                if e.get("method") == "Network.requestWillBeSent"]
        return {
            "ready": ready,
            "value": parsed,
            "exception": ev.get("exceptionDetails"),
            "pageExceptions": [str(p.get("exception", {}).get("description") or p.get("text"))[:200]
                               for p in page_errors],
            "requestsTotal": len(reqs),
            "nonFileRequests": [u for u in reqs if not u.startswith("file:")][:10],
            "metrics": {"width": width, "height": height, "motion": motion,
                        "pageJs": os.path.basename(page_js), "initJs": os.path.basename(init_js or "")},
        }
    finally:
        proc.kill()
        time.sleep(1)


def selftest():
    print("=== самопроверка транспорта ===")
    w = start_edge(9399, os.path.expandvars(r"E:\tmp\edge8_9399"))
    try:
        c = connect(9399)
        c.call("Page.enable")
        c.call("Page.navigate", {"url": "about:blank"})
        time.sleep(1)
        r = c.call("Runtime.evaluate", {"expression": "1+1", "returnByValue": True})
        got = r.get("result", {}).get("value")
        print(f"eval 1+1 = {got}")
        return 0 if got == 2 else 1
    finally:
        w.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--widths", default="375,768,1440")
    ap.add_argument("--port", type=int, default=9347)
    ap.add_argument("--page", default=PAGE_JS)
    ap.add_argument("--init", default=None)
    ap.add_argument("--out", default=OUT_JSON)
    ap.add_argument("--motion", default=None, choices=["reduce", "no-preference"])
    ap.add_argument("--keytest", action="store_true",
                    help="после сценария дать доверенный Enter на сфокусированном чипе тем")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    out = {}
    for i, ws in enumerate([int(x) for x in a.widths.split(",")]):
        h = {375: 740, 768: 900}.get(ws, 900)
        m = measure(ws, h, a.port + i, page_js=a.page, motion=a.motion, init_js=a.init,
                    keytest=a.keytest)
        out[str(ws)] = m
        v = m["value"] or {}
        seen = []

        def walk(x, path):
            if isinstance(x, dict):
                for k, val in x.items():
                    if k == "docOverflow" and isinstance(val, (int, float)):
                        seen.append((path, val))
                    else:
                        walk(val, path + "/" + str(k))
            elif isinstance(x, list):
                for val in x:
                    walk(val, path)

        walk(v, "")
        nz = [f"{p}={val}" for p, val in seen if val]
        print(f"--- {ws}x{h}: готовности={m['ready']} запросов={m['requestsTotal']} "
              f"вне-file={len(m['nonFileRequests'])} исключений={len(m['pageExceptions'])} "
              f"overflow-точек={len(seen)} ненулевые={nz if nz else 0} "
              f"ключи={sorted(v.keys())[:10]}", flush=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("записано:", a.out)


if __name__ == "__main__":
    main()
