"""Перезапуск тестового gateway без сноса бэкенда: снимает только сам шлюз.

gw_ui_smoke.py --stop бьёт по дереву (/T) и уносит вместе с gateway живую Страту 8082 —
 веса тогда грузятся заново минут полтора. Здесь — taskkill без /T, затем штатный старт.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time
import urllib.request

TMP = pathlib.Path(r"E:\tmp")
PID = TMP / "gw-ui-gateway.pid"
SMOKE = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\gw_ui_smoke.py")
PY = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe")


def health(port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            return f"{r.status} {r.read(160).decode('utf-8', 'replace')}"
    except Exception as e:  # noqa: BLE001
        return f"нет ({type(e).__name__})"


def main() -> int:
    if PID.exists():
        pid = int(PID.read_text().strip())
        r = subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        out = (r.stdout or b"") + (r.stderr or b"")
        print(f"снят gateway pid={pid}: {out.decode('utf-8', 'replace').strip()}")
        PID.unlink(missing_ok=True)
        time.sleep(1.5)
    print("после снятия: 8083", health(8083), "| 8082", health(8082))
    p = subprocess.run([str(PY), "-X", "utf8", str(SMOKE)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print((p.stdout or "").strip())
    if p.returncode:
        print("старт не удался:", (p.stderr or "")[-800:], file=sys.stderr)
        return p.returncode
    print("после старта: 8083", health(8083), "| 8082", health(8082))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
