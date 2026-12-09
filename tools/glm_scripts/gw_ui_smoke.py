"""Поднимает gateway на изолированном конфиге для приёмки фронта: свой БД-файл, порт 8083.

Ничего не трогает в боевом gateway: конфиг копируется в E:\\tmp с другими путями к db и memory.
Запускает процесс detached и печатает pid — остановить потом тем же скриптом с --stop.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

GW = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\gateway")
CFG = GW / "config.json"
TMP = pathlib.Path(r"E:\tmp")
TEST_CFG = TMP / "gw-ui-config.json"
DB = TMP / "gw-ui-sessions.db"
MEM = TMP / "gw-ui-memory"
LOG = TMP / "gw-ui-gateway.log"
PID = TMP / "gw-ui-gateway.pid"
PORT = 8083
PY = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe")


def stop() -> int:
    if not PID.exists():
        print("pid-файла нет — нечего останавливать")
        return 0
    pid = int(PID.read_text().strip())
    r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    # text=True здесь ломается: taskkill пишет в OEM-кодовой странице, а читатель-поток ждёт utf-8,
    # и в результате stdout/stderr становятся None
    out = (r.stdout or b"") + (r.stderr or b"")
    print(out.decode("utf-8", "replace").strip() or f"taskkill rc={r.returncode}")
    PID.unlink(missing_ok=True)
    return r.returncode


def probe(path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=6) as r:
            return r.status, r.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"").decode("utf-8", "replace")[:400]
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}"


def main() -> int:
    if "--stop" in sys.argv:
        return stop()
    TMP.mkdir(exist_ok=True)
    MEM.mkdir(exist_ok=True)
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    cfg["db"] = str(DB)
    cfg["memory_dir"] = str(MEM)
    cfg["port"] = PORT
    TEST_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    if DB.exists():
        DB.unlink()
    cmd = [str(PY), str(GW / "server.py"), "--config", str(TEST_CFG), "--port", str(PORT)]
    with LOG.open("w", encoding="utf-8", errors="replace") as fh:
        p = subprocess.Popen(cmd, cwd=str(GW), stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=0x00000008 | 0x00000200)  # DETACHED + NEW_PROCESS_GROUP
    PID.write_text(str(p.pid))
    print(f"pid={p.pid} port={PORT} cmd={' '.join(cmd)}")
    for _ in range(30):
        code, body = probe("/health")
        if code == 200:
            break
        time.sleep(0.5)
    else:
        print("gateway не поднялся; лог:", LOG.read_text(errors="replace")[-1500:])
        return 1
    for path in ("/health", "/v1/models", "/admin/api/models", "/admin/api/metrics", "/v1/sessions",
                 "/", "/web/app.js", "/web/md.js", "/web/i18n.js", "/web/style.css", "/admin",
                 "/web/../server.py", "/admin/api/profile?slug=strata-kat-iq4xs"):
        code, body = probe(path)
        print(f"{code:>4} {path} :: {body[:180].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
