"""Слушающие порты стенда и кто именно слушает: остаток движка после остановки прогона виден только здесь.

Зачем: kill дерева процессов не гарантирует, что порт освободился, — обвязка могла оставить ребёнка.
Мерка печатает PID и имя процесса на каждом TCP-листене из диапазона стенда, поэтому «порт чист» и
«порт держит strata-q36» различимы без догадок.

    python -X utf8 ports_listen.py
"""
import re
import subprocess

PORTS = range(8080, 8110)
KILL = {"strata-q36.exe", "python.exe", "llama-server.exe", "cmd.exe", "conhost.exe"}


def main():
    out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    names = {}
    tl = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                        encoding="utf-8", errors="replace").stdout
    for line in tl.splitlines():
        p = line.split('","')
        if len(p) >= 2:
            names[p[0].strip('"')] = p[1]
    rows = {}
    for line in out.splitlines():
        m = re.search(r"TCP\s+\S+:(\d+)\s+\S+\s+LISTENING\s+(\S+)", line)
        if not m:
            continue
        port, pid = int(m.group(1)), m.group(2)
        if port in PORTS:
            rows.setdefault(port, set()).add(pid)
    if not rows:
        print("в диапазоне 8080-8109 ничего не слушает")
        return 0
    for port in sorted(rows):
        who = []
        for pid in sorted(rows[port]):
            img = next((n for n, p in names.items() if p == pid), "?")
            who.append("%s pid=%s" % (img, pid))
        print("порт %-5d %s" % (port, ", ".join(who)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
