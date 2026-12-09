"""Отсоединяемый зонд стоимости `inbox_autopilot --plan`: сначала 1 носитель 134 МиБ, потом весь сухой прогон.

Фиксирует walls/secs и пик RSS на каждый прогон, чтобы отличить фиксированную стоимость реестра
и IDF от стоимости на байт, и пишет метки в plan-times.txt по мере продвижения.
"""
import os
import ctypes
import threading
import subprocess
import sys
import time

DOCS = "C:/Projects/Strata-3060Ti/docs"
MARK = "E:/tmp/log2md/plan-times.txt"
RUNS = [("one", "C:/Projects/Strata-3060Ti/tmp/log2md-one"),
        ("big", "C:/Projects/Strata-3060Ti/tmp/log2md-big"),
        ("full", "C:/Projects/Strata-3060Ti/tmp/log2md-dryrun")]


class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t)]


def peak_rss(pid):
    """Рабочий набор ребёнка через psapi; при отказе - None, чтобы не подменять замер оценкой."""
    try:
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not h:
            return None
        m = _PMC()
        m.cb = ctypes.sizeof(m)
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(m), m.cb)
        ctypes.windll.kernel32.CloseHandle(h)
        return int(m.WorkingSetSize) if ok else None
    except Exception:
        return None


def note(text):
    with open(MARK, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("%s %s\n" % (time.strftime("%H:%M:%S"), text))


def main():
    for name, root in RUNS:
        out = "E:/tmp/log2md/plan-%s.txt" % name
        err = "E:/tmp/log2md/plan-%s.err" % name
        t0 = time.time()
        note("START %s root=%s" % (name, root))
        with open(out, "wb") as fo, open(err, "wb") as fe:
            p = subprocess.Popen([sys.executable, os.path.join(DOCS, "inbox_autopilot.py"),
                                  "--root", root, "--plan"], cwd=DOCS, stdout=fo, stderr=fe)
            peak = [0]

            def watch():
                while p.poll() is None:
                    rss = peak_rss(p.pid)
                    if rss and rss > peak[0]:
                        peak[0] = rss
                    time.sleep(1.0)

            th = threading.Thread(target=watch, daemon=True)
            th.start()
            p.wait()
            th.join(timeout=2.0)
        dur = time.time() - t0
        note("DONE %s rc=%d secs=%.1f пикRSSMB=%s байтВывода=%d" % (
            name, p.returncode, dur, round(peak[0] / 1048576.0, 1) if peak[0] else None,
            os.path.getsize(out)))
    note("PLAN_ALL_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
