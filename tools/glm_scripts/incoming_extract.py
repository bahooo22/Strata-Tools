"""Извлечение входящей доставки из журнала сеанса и сверка с носителем автора.

Ищет записи роли `user`, несущие обёртку `qoder_delegated_input_sources` и иглу, печатает время, размер
текстового блока и отпечаток, сохраняет тело в файл `.incoming.md` и сравнивает с носителем автора.
Живые иероглифы не печатаются.

Запуск: PYTHONUTF8=1 python -X utf8 incoming_extract.py --needle ПОДСТРОКА
        [--carrier ПУТЬ] [--journal ПУТЬ] [--last 3]
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
WRAPPER = "qoder_delegated_input_sources"
LOG = pathlib.Path("C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
ap = argparse.ArgumentParser()
ap.add_argument("--needle", required=True)
ap.add_argument("--carrier", default="")
ap.add_argument("--journal", default=str(LOG / "b8bd12b8-6374-404d-a27b-d1937edfbc11.jsonl"))
ap.add_argument("--last", type=int, default=3)
ap.add_argument("--out", default="")
a = ap.parse_args()

log = pathlib.Path(a.journal)
if not log.is_file():
    print("ЖУРНАЛ НЕ НАЙДЕН:", log)
    sys.exit(2)

hits = []
total = size = 0
with log.open("rb") as fh:
    for n, raw in enumerate(fh, 1):
        total += 1
        size += len(raw)
        line = raw.decode("utf-8", "replace")
        if a.needle not in line or WRAPPER not in line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") or {}
        if (rec.get("role") or msg.get("role")) != "user":
            continue
        body = []
        for b in msg.get("content") or []:
            if isinstance(b, dict) and b.get("type") == "text":
                txt = b.get("text") or ""
                if WRAPPER in txt and a.needle in txt:
                    close = "</%s>" % WRAPPER
                    tail = txt.split(close, 1)[1] if close in txt else txt.split(WRAPPER, 1)[1]
                    body.append(tail.lstrip("\n"))
        if body:
            hits.append((n, rec.get("timestamp") or "-", len(body), max(body, key=len)))

print("журнал: записей %d | %d Б | sha12 %s" % (total, size, hashlib.sha256(log.read_bytes()).hexdigest()[:12]))
print("доставок с иглой: %d" % len(hits))
for n, stamp, nblk, txt in hits[-a.last:]:
    enc = txt.encode("utf-8")
    print("запись %d | %s | блоков %d | тело %d Б | sha12 %s | строк %d | CJK %d"
          % (n, stamp, nblk, len(enc), hashlib.sha256(enc).hexdigest()[:12],
             len(txt.splitlines()), len(CJK.findall(txt))))
    if a.out:
        p = pathlib.Path(a.out)
        p.write_bytes(enc)
        print("  сохранено: %s" % p)
    if a.carrier:
        c = pathlib.Path(a.carrier)
        if not c.is_file():
            print("  НОСИТЕЛЬ НЕ НАЙДЕН:", c)
            continue
        craw = c.read_bytes()
        norm = craw.replace(b"\r\n", b"\n")
        print("  носитель: %d Б | sha12 %s | после LF-нормализации %d Б | sha12 %s"
              % (len(craw), hashlib.sha256(craw).hexdigest()[:12], len(norm),
                 hashlib.sha256(norm).hexdigest()[:12]))
        print("  равно носителю: %s | равно после LF: %s"
              % (enc == craw, enc == norm))
