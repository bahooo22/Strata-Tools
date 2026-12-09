"""Фактическое число тестов gateway канонической командой из README.

    python gateway_test_count.py [--out-dir glm/2026-11-08_session]

Команда ровно та, что заявлена в harness/README.md: из рабочего каталога harness запускается
engine\\.venv\\Scripts\\python.exe -m unittest discover -s gateway\\tests -v
Скрипт ничего не чинит: снимает Ran/OK/FAILED, имена падающих тестов с причиной и число по модулям,
полный сырой вывод кладёт в лог, чтобы число в README можно было сверить файлом.
"""
from __future__ import annotations

import argparse
import collections
import pathlib
import re
import subprocess
import sys
import time

HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")
PY = HARNESS.parent / "engine" / ".venv" / "Scripts" / "python.exe"
CMD = [str(PY), "-m", "unittest", "discover", "-s", r"gateway\tests", "-v"]


def dec(b: bytes) -> str:
    """Дочерний вывод идёт в кодировке консоли (обычно cp1251), поэтому перебор, а не жёсткий utf-8."""
    for enc in ("utf-8", "cp1251"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
    a = ap.parse_args()
    if getattr(sys.stdout, "reconfigure", None):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not PY.exists():
        raise SystemExit(f"[FAIL] нет venv-питона: {PY}")
    if not HARNESS.is_dir():
        raise SystemExit(f"[FAIL] нет рабочего каталога: {HARNESS}")

    started = time.strftime("%Y-%m-%d %H:%M:%S")
    p = subprocess.run(CMD, cwd=HARNESS, capture_output=True, timeout=1800)
    raw = dec(p.stdout) + (("\n" + dec(p.stderr)) if p.stderr else "")
    out_dir = pathlib.Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = out_dir / "gateway-tests-unittest.log"
    log.write_text(f"$ cd {HARNESS}\n$ {' '.join(CMD)}\n# start {started} rc={p.returncode}\n\n{raw}\n",
                   encoding="utf-8")

    ran = re.search(r"Ran (\d+) tests in [\d.]+s", raw)
    tail = re.search(r"^(OK|FAILED)\b.*", raw, re.M)
    per = collections.Counter()
    for m in re.finditer(r"^(test_\w+ \(([\w.]+))", raw, re.M):
        per[m.group(2).split(".")[0]] += 1
    bad = re.findall(r"^(?:FAIL|ERROR): (\S+)", raw, re.M)
    skipped = len(re.findall(r"^test_\S+.*skipped", raw, re.M))

    print(f"команда: {' '.join(CMD)}  (cwd={HARNESS})")
    print(f"старт: {started}, rc={p.returncode}")
    print(f"Ran: {ran.group(1) if ran else '{{нет строки Ran}}'}  тестов")
    print(f"итог: {tail.group(0) if tail else '{{нет итога}}'}")
    print("по модулям: " + (", ".join(f"{k}={v}" for k, v in sorted(per.items())) or "{{не разобрано}"))
    print(f"skipped-строк: {skipped}, падений/ошибок: {len(bad)}")
    for name in bad:
        print(f"  падает: {name}")
    print(f"полный вывод: {log} ({log.stat().st_size} байт, {len(log.read_text(encoding='utf-8').splitlines())} строк)")
    return 0 if ran else 1


if __name__ == "__main__":
    raise SystemExit(main())
