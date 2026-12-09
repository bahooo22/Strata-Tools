"""Контроль сборки записи в bench_dialog.py без GPU (НЕ замена гейта 2).

Заглушка поднимает HTTP-ответчик /health и /completion на 127.0.0.1:8897 и запускает
настоящий bench_dialog.py с моделью с D: SSD, чтобы прошёл весь новый код: префлайт по
носителю, сборка cmd, сборка rec и печать JSONL. Сервер здесь подменён, поэтому это
контроль формата СТРОКИ, а не замер: pp/tg в таком журнале выдуманные.

Гейт 2 (живой llama-server на D: SSD) остаётся неснятым до слова пользователя.

Коды выхода: 0 - все восемь новых полей в каждой строке и саботаж пойман, 1 - находки,
2 - проверка не состоялась.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = pathlib.Path(__file__).resolve().parent
BENCH = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs\scripts\research\bench_dialog.py")
SERIES = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs\scripts\research\series_report.py")
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
MODEL_SSD = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
REAL_LOG = pathlib.Path(r"E:\tmp\dialog-llama.log")
PORT = 8897
CARRIER = ("exe", "args", "model_path", "disk", "env", "engine_commit", "llama_commit",
           "ram_free_gib")
STUB_CMD = GLM / "stub-server.cmd"
JOURNAL = GLM / "piece6-stub-journal.jsonl"

FAILS: list[str] = []
OUT: list[str] = []


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"status": "ok"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        prompt_len = len(json.loads(raw).get("prompt", "")) if n else 0
        self._send({"content": "stub-answer",
                    "timings": {"prompt_n": prompt_len, "cache_n": 0,
                                "prompt_per_second": 123.4, "predicted_per_second": 5.6,
                                "predicted_n": 1}})


def main() -> int:
    GLM.mkdir(parents=True, exist_ok=True)
    backup = None
    if REAL_LOG.exists():
        backup = GLM / "dialog-llama.log.bak-stub-control"
        shutil.copy2(REAL_LOG, backup)
        say(f"журнал {REAL_LOG} отложен в {backup.name} ({backup.stat().st_size} Б)")
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        rc, text = run_bench()
    finally:
        server.shutdown()
        if backup is not None:
            shutil.copy2(backup, REAL_LOG)
            say(f"журнал восстановлен из отложенной копии ({REAL_LOG.stat().st_size} Б)")
    say(f"bench_dialog rc={rc}")
    if rc:
        say(text[-2000:])
        FAILS.append(f"прогон на заглушке дал rc={rc}")
        return finish()
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("{")]
    say(f"строк JSONL получено: {len(lines)}")
    if not lines:
        FAILS.append("ни одной строки замера не выведено — контроль не состоялся")
        return finish()
    JOURNAL.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for i, line in enumerate(lines, 1):
        data = json.loads(line)
        missing = [k for k in CARRIER if k not in data or data[k] in (None, "", [], {})]
        disk = data.get("disk") or {}
        say(f"ход {i}: поля носителя={len(CARRIER) - len(missing)} из 8 "
            f"drive={disk.get('drive')} media={disk.get('media')} "
            f"ram_free_gib={data.get('ram_free_gib')} engine={data.get('engine_commit')} "
            f"llama={data.get('llama_commit')} args={len(data.get('args') or [])} шт"
            + (f" ПРОПУЩЕНО: {missing}" if missing else ""))
        if missing:
            FAILS.append(f"ход {i}: нет полей носителя {missing}")
    if (json.loads(lines[0]).get("disk") or {}).get("media") != "SSD":
        FAILS.append("гейт-контроль: media не SSD на модели с D: — мерка врёт")
    rc_s, text_s = subprocess.run([sys.executable, "-X", "utf8", str(SERIES), str(JOURNAL),
                                   "--need-carrier"], capture_output=True,
                                  text=True, errors="replace").returncode, None
    say(f"журнал заглушки через series_report --need-carrier: rc={rc_s}")
    if rc_s:
        FAILS.append(f"журнал с полным носителем не принят меркой (rc={rc_s})")
    nodisk = GLM / "piece6-stub-journal-nodisk.jsonl"
    stripped = [{k: v for k, v in json.loads(ln).items() if k != "disk"} for ln in lines]
    nodisk.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in stripped) + "\n",
                      encoding="utf-8")
    proc = subprocess.run([sys.executable, "-X", "utf8", str(SERIES), str(nodisk),
                           "--need-carrier"], capture_output=True, text=True, errors="replace")
    say(f"саботаж на копии настоящего журнала (убран disk): rc={proc.returncode}")
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if "carrier" in ln or "disk" in ln]
    for ln in tail:
        say("  " + ln)
    if proc.returncode == 0 or "disk" not in proc.stdout + proc.stderr:
        FAILS.append("саботаж на копии журнала заглушки не пойман")
    return finish()


def run_bench() -> tuple[int, str]:
    STUB_CMD.write_text(f'@echo off\r\n"{sys.executable}" -c "import time; time.sleep(90)"\r\n',
                        encoding="ascii")
    proc = subprocess.run([sys.executable, "-X", "utf8", str(BENCH), "--model", MODEL_SSD,
                           "--ctx", "8192", "--fill", "64", "--n", "1", "--turns", "2",
                           "--port", str(PORT), "--tag", "piece6-stub-control",
                           "--bin", str(STUB_CMD)],
                          capture_output=True, text=True, errors="replace", timeout=300)
    return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


def finish() -> int:
    say("ИТОГ: провалов=" + str(len(FAILS)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    (GLM / "piece6-stub-record-control.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    say(f"носитель контроля: {GLM / 'piece6-stub-record-control.txt'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
