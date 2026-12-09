# -*- coding: utf-8 -*-
"""Приёмка склейки шага (g): sync_docs.bat -> inbox_autopilot --watch.

Три меры, ни одна не трогает живой inbox:
1) подстановка аргумента в бите проверяется копией файла, где вместо python стоит echo;
2) цикл наблюдателя запускается на песочнице (--root), где настоящего inbox нет: пустой inbox
   не обязан считаться провалом меры, наблюдатель обязан ЖИТЬ и молчать;
3) --watch не сочетается с одноразовыми флагами и требует интервал >= 1.

Чтение вывода — отдельным потоком: readline() блокирует пробу навсегда ровно тогда, когда
наблюдатель молчит (а молчать он и должен).
"""
import hashlib
import pathlib
import queue
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
BAT = ROOT / "docs" / "sync_docs.bat"
AUTO = ROOT / "docs" / "inbox_autopilot.py"
DATA_JS = ROOT / "docs" / "data.js"
FAILS = []


def check(label, cond, detail=""):
    print("%-6s %s %s" % ("PASS" if cond else "FAIL", label, detail))
    if not cond:
        FAILS.append(label)


def drain(p, seconds):
    """Собрать строки stdout за отведённое время; поток-читатель не мешает молчанию."""
    q = queue.Queue()

    def rd():
        try:
            for line in iter(p.stdout.readline, ""):
                q.put(line.rstrip())
                if q.qsize() > 40:
                    return
        except (ValueError, OSError):
            q.put("")

    t = threading.Thread(target=rd, daemon=True)
    t.start()
    lines = []
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            lines.append(q.get(timeout=max(0.05, deadline - time.time())))
        except queue.Empty:
            break
    return lines


def sha(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def bat_probe():
    text = BAT.read_text(encoding="utf-8")
    check("бите зовёт автоматику, а не build_manifest",
          "inbox_autopilot.py --watch %INTERVAL%" in text and "build_manifest.py --watch" not in text)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sync-bat-probe-"))
    stub = tmp / "probe.bat"
    stub.write_text(text.replace("python inbox_autopilot.py", "@echo АРГИ:"),
                    encoding="utf-8", newline="\r\n")
    for argv in ([], ["5"]):
        p = subprocess.run(["cmd", "/c", str(stub)] + argv, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        want = "2" if not argv else argv[0]
        got = [l.strip() for l in p.stdout.splitlines() if "АРГИ" in l]
        check("подстановка интервала для %s" % (argv or "без аргумента"),
              any(l.endswith("--watch " + want) for l in got), "| ".join(got))


def run_watch(args, sandbox, quiet=4.0):
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(AUTO), "--root", str(sandbox)] + args,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    lines = []
    deadline = time.time() + 12
    while time.time() < deadline:
        head = drain(p, 0.5)
        if head:
            lines += head
            break
    lines += drain(p, quiet)
    rc = p.poll()
    p.kill()
    p.wait()
    return lines, rc


def watch_probe():
    before = sha(DATA_JS)
    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="watch-sandbox-"))
    (sandbox / "inbox").mkdir()
    lines, rc = run_watch(["--watch", "1"], sandbox)
    blob = "\n".join(lines)
    check("цикл стартует по флагу --watch", "слежу за" in blob, blob.splitlines()[:1])
    # Root разрешает путь, а resolve() поднимает букву диска в верхний регистр — сравнивать
    # надо по нормализованному пути, иначе мера краснела бы на регистре, а не на деле.
    check("песочница объявлена как песочница",
          str(sandbox.resolve() / "inbox").lower() in blob.lower())
    check("пустой inbox не обрывает наблюдателя", rc is None, "rc=%s" % rc)
    check("пустой песочный inbox не порождает записей",
          "записано" not in blob and "пересобрана" not in blob, blob)
    check("в песочнице ни одного файла", not [f for f in sandbox.rglob("*") if f.is_file()])
    check("живая витрина не тронута", sha(DATA_JS) == before)

    # Нет папки inbox совсем: тот же промах, что ловил пустой inbox, только грубее.
    empty = pathlib.Path(tempfile.mkdtemp(prefix="watch-noinbox-"))
    lines2, rc2 = run_watch(["--watch", "1"], empty, quiet=2.0)
    check("наблюдатель живёт и без папки inbox", "слежу за" in "\n".join(lines2) and rc2 is None,
          "rc=%s" % rc2)

    # Отказ должен быть с причиной, а не молчаливым уходом в цикл.
    bad, rc_bad = run_watch(["--watch", "0"], sandbox, quiet=1.0)
    check("интервал 0 отклонён с причиной", rc_bad == 2 and "не меньше 1" in "\n".join(bad),
          "\n".join(bad)[:120])
    mix, rc_mix = run_watch(["--watch", "1", "--adopt"], sandbox, quiet=1.0)
    check("--watch с --adopt отклонён", rc_mix == 2 and "не сочетается" in "\n".join(mix),
          "\n".join(mix)[:120])
    return blob


bat_probe()
watch_probe()
print("data.js жив, байт %d" % DATA_JS.stat().st_size)
print("\nПРОБА %s (%d провалов)" % ("ЗЕЛЁНАЯ" if not FAILS else "ПРОВАЛЕНА", len(FAILS)))
for f in FAILS:
    print("  провал: %s" % f)
sys.exit(0 if not FAILS else 1)
