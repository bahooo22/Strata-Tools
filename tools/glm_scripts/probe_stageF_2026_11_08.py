"""Диагностика провала этапа F (llama llmfan Q5_K_S 160k) — только чтение файлов и процессов.

    python probe_stageF_2026_11_08.py [--selftest]

Печатает: таймстампы и размеры первичников (журнал очереди, JSONL, журнал движка), разбор строки
print_timing по чанкам (первый, последний, максимум токенов, накопленное время), строку load time
из журнала движка, а также список живых процессов bash/python/llama-server с временем старта и
командной строкой. Никаких прогонов, ничего не перезапускается.

--selftest обязан отличить пустой/отсутствующий вход от найденного: на заведомо пустом наборе
вывод должен быть FAIL, а не «зелёный» 0.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import subprocess
import sys

TMP = pathlib.Path(r"E:\tmp")
SES = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
LOG160 = TMP / "llama-llmfan-q5-160k-p1.log"
QUEUE_LOG = TMP / "queue-llmfan-llama.log"
JSONL = SES / "grid-llmfan-q5-2026-11-08.jsonl"

ROW = re.compile(r"prompt processing, n_tokens =\s*(\d+),.*?t =\s*([\d.]+) s / ([\d.]+) tokens per second")
LOAD = re.compile(r"load time =\s*([\d.]+) ms")


def ts(p: pathlib.Path) -> str:
    if not p.exists():
        return "нет файла"
    m = dt.datetime.fromtimestamp(p.stat().st_mtime)
    return f"{p.stat().st_size:>8} байт  mtime {m:%Y-%m-%d %H:%M:%S}"


def text(p: pathlib.Path) -> str:
    """Чужие журналы пишет python без -X utf8, то есть в кодовой странице консоли.

    Строгое UTF-8 чтение превращает такие байты в replacement-символы, и мерка на собственном
    дампе начинает ловить «иероглифы». Поэтому: сначала настоящий UTF-8, потом cp1251, потом cp866.
    """
    if not p.exists():
        return ""
    raw = p.read_bytes()
    for enc in ("utf-8", "cp1251", "cp866"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def chunks(p: pathlib.Path):
    rows = []
    for line in text(p).splitlines():
        m = ROW.search(line)
        if m:
            rows.append((int(m.group(1)), float(m.group(2)), float(m.group(3))))
    return rows


def tail(p: pathlib.Path, n: int = 4):
    return text(p).splitlines()[-n:]


def processes() -> list[str]:
    """Список живых процессов без пайпа: powershell пишет в stdout, rc проверяется отдельно.

    Строковый capture (text=True) на python 3.14 роняет reader-поток на cp866-байтах внутри
    чужих командных строк: stdout приходит None, и живость превращается в ложную пустоту.
    Поэтому байты декодируем сами той же цепочкой, что и журналы, а пустой вывод помечаем.
    """
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='bash.exe' OR Name='sh.exe' "
          "OR Name='python.exe' OR Name='llama-server.exe' OR Name='llama-strata.exe'\" "
          "| ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.CreationDate, $_.CommandLine }")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    raw = r.stdout or b""
    out = ""
    for enc in ("utf-8", "cp1251", "cp866"):
        try:
            out = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        out = raw.decode("utf-8", errors="replace")
    if r.returncode:
        err = (r.stderr or b"").decode("utf-8", errors="replace")
        return [f"powershell rc={r.returncode}: {(out + err)[-300:]}"]
    rows = [l for l in out.splitlines() if l.strip()]
    return rows or ["powershell rc=0, вывод пуст — живость не подтверждена"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        good = chunks(LOG160)
        empty = chunks(TMP / "net-present-2026-11-08.log")
        print(f"самотест: чанков на реальном журнале {len(good)}, на отсутствующем {len(empty)}")
        ok = len(good) > 3 and len(empty) == 0
        print(f"самотест: {'OK' if ok else 'ЕСТЬ'} — мерка различает пустой прогон и настоящий")
        return 0 if ok else 1

    print("=== первичники")
    for p in (QUEUE_LOG, LOG160, JSONL, TMP / "gpu_queue_run.sh",
              SES / "gpu_queue_2026-11-08.sh", TMP / "gpu_busy.ps1",
              TMP / "queue-heretic-ub8k.log", TMP / "llama-heretic-q4km-ub8k-64k-p1.log"):
        print(f"  {ts(p)}  {p}")

    print("=== хвост журнала очереди этапа F (после truncate принадлежит одному экземпляру)")
    for l in tail(QUEUE_LOG, 20):
        print(f"  | {l}")

    print("=== JSONL: строки целиком")
    for i, l in enumerate(text(JSONL).splitlines(), 1):
        print(f"  :{i} {l}")

    rows = chunks(LOG160)
    print(f"=== чанк-кривая 160k: чанков {len(rows)}")
    if rows:
        n, t, r = rows[0]
        print(f"  первый чанк: n_tokens {n} за {t} с ({r} tok/s)")
        n2, t2, r2 = rows[-1]
        dt_ = t2 - t
        dn = n2 - n
        print(f"  последний чанк: n_tokens {n2} за {t2} с ({r2} tok/s)")
        print(f"  прирост последнего интервала: токенов {dn}, секунд {dt_:.2f}")
        if len(rows) > 1 and dn > 0 and dt_ > 0:
            print(f"  предельная скорость последнего интервала {dn / dt_:.1f} tok/s")
        prev_n = None
        for (nn, tt, rr) in rows:
            if prev_n is not None and prev_n >= nn:
                print(f"  внимание: n_tokens уменьшился {prev_n} -> {nn} (журнал перезаписан)")
            prev_n = nn
    for line in tail(LOG160, 6):
        print(f"  хвост движка | {line}")
    txt = text(LOG160)
    lm = LOAD.search(txt)
    print(f"  load time из журнала: {lm.group(1) + ' ms' if lm else 'строка не найдена'}")
    pp = [l for l in txt.splitlines() if "prompt processing" in l][-1:] or ["нет"]
    print(f"  последние prompt processing: {pp[0][:160]}")

    print("=== живые процессы (bash / sh / python / llama-server / llama-strata)")
    proc = processes()
    print(f"  записей: {len(proc)}")
    for l in proc:
        print(f"  {l[:400]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
