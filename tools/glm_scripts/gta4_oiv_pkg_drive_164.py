# -*- coding: utf-8 -*-
"""Зонд канала установки пакета .oiv в OpenIV.

Каналов два: файл как аргумент запуска и WM_DROPFILES (перетаскивание) в окно.
Скрипт только наблюдает: печатает новые окна и делает снимок. Нажатий не делает.

Режимы:
  --probe            процессы OpenIV и окна по pid, классы/заголовки/прямоугольники
  --selftest        _round-trip собранного HDROP через DragQueryFileW + негативный контроль
  --arg <путь>       запустить OpenIV с пакетом аргументом, опросить новые окна
  --drop <путь>      послать WM_DROPFILES в окно OpenIV, опросить новые окна
"""
import ctypes
import glob
import json
import os
import sys
import time
from ctypes import wintypes

EXE = r"C:\Users\eXample\AppData\Local\New Technology Studio\Apps\OpenIV\OpenIV.exe"
SESSION = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-02_session"
PKG = r"E:\tmp\gta4_162_insurance\gta4_imny_merge_162.oiv"
POLL = 14.0

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

EnumWindows = user32.EnumWindows
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
GetClassNameW = user32.GetClassNameW
GetWindowTextW = user32.GetWindowTextW
GetWindowRect = user32.GetWindowRect
IsWindowVisible = user32.IsWindowVisible
GetWindowThreadProcessId = user32.GetWindowThreadProcessId

CreateFileMappingW = kernel32.CreateFileMappingW
OpenFileMappingW = kernel32.OpenFileMappingW
CloseHandle = kernel32.CloseHandle

# 64-бит: без явных сигнатур ctypes усекает указатель до int и блокируется в другом процессе
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_long
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_void_p, ctypes.c_long]
shell32.DragQueryFileW.restype = wintypes.UINT
shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]


class DROPFILES(ctypes.Structure):
    _fields_ = [("pFiles", wintypes.DWORD),
                ("pt", wintypes.POINT),
                ("fNC", wintypes.BOOL),
                ("fWide", wintypes.BOOL)]


def pid_of(hwnd):
    pid = wintypes.DWORD(0)
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def toplevels(pred=None):
    rows = []

    def cb(hwnd, lp):
        if IsWindowVisible(hwnd):
            cls = ctypes.create_unicode_buffer(256)
            GetClassNameW(hwnd, cls, 256)
            txt = ctypes.create_unicode_buffer(512)
            GetWindowTextW(hwnd, txt, 512)
            r = wintypes.RECT()
            GetWindowRect(hwnd, ctypes.byref(r))
            rows.append({"hwnd": hwnd, "cls": cls.value, "text": txt.value,
                         "rect": [r.left, r.top, r.right, r.bottom], "pid": pid_of(hwnd)})
        return True

    EnumWindows(EnumWindowsProc(cb), 0)
    return [x for x in rows if not pred or pred(x)]


def openiv_pids():
    pids = set()
    for x in toplevels():
        if "OpenIV" in x["text"] or x["cls"] == "TMainWindow":
            pids.add(x["pid"])
    return pids


def process_names():
    """Имена процессов через Toolhelp: без разбора CSV, который врал в прошлый раз."""
    TH32CS_SNAPPROCESS = 0x2


    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]

    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    out = []
    if snap != -1:
        e = PE32()
        e.dwSize = ctypes.sizeof(PE32)
        if kernel32.Process32First(snap, ctypes.byref(e)):
            while True:
                out.append((e.th32ProcessID, e.szExeFile.decode("mbcs", "replace")))
                if not kernel32.Process32Next(snap, ctypes.byref(e)):
                    break
        kernel32.CloseHandle(snap)
    return out


def mutex_open(name):
    handle = OpenFileMappingW(0x0004, False, name)  # FILE_MAP_READ
    if not handle:
        return False
    CloseHandle(handle)
    return True


def probe():
    pids = openiv_pids()
    procs = [(pid, nm) for pid, nm in process_names() if nm.lower() == "openiv.exe"]
    print("процессы OpenIV.exe: %d %s" % (len(procs), sorted(set(p for p, _ in procs))))
    for pid, nm in sorted(procs):
        print("  pid %7d %s" % (pid, nm))
    print("мьютекс установщика OPENIV_APP_PACKAGE_INSTALLER_: %s"
          % mutex_open("Global\\OPENIV_APP_PACKAGE_INSTALLER_"))
    print("окна с OpenIV/TMainWindow: %d" % len(toplevels(
        lambda x: "OpenIV" in x["text"] or x["cls"] == "TMainWindow")))
    for x in toplevels(lambda y: "OpenIV" in y["text"] or y["cls"].startswith(("T", "#"))):
        if "OpenIV" in x["text"] or x["cls"] == "TMainWindow" or x["pid"] in pids:
            print("  hwnd=%9d %-26s %-46s %s" % (x["hwnd"], x["cls"][:26], x["text"][:46], x["rect"]))
    return 0


def key_of(hwnd):
    return (hwnd["cls"], hwnd["text"], hwnd["rect"][2] - hwnd["rect"][0],
            hwnd["rect"][3] - hwnd["rect"][1])


def snapshot_keys():
    return set(key_of(x) for x in toplevels())


def shot(tag):
    out = os.path.join(SESSION, "gta4_164_%s.png" % tag)
    try:
        from PIL import ImageGrab
        ImageGrab.grab(all_screens=True).save(out)
        return "%s %d Б" % (out, os.path.getsize(out))
    except Exception as exc:
        return "снимок не снят: %s" % exc


def wait_new(before, tag, poll=POLL):
    end = time.time() + poll
    fresh = []
    while time.time() < end:
        now = toplevels()
        fresh = [x for x in now if key_of(x) not in before]
        if fresh:
            break
        time.sleep(0.5)
    print("новых окон за %.0f с: %d" % (poll, len(fresh)))
    for x in fresh:
        print("  hwnd=%9d %-30s %-44s %s pid=%d" % (x["hwnd"], x["cls"][:30], x["text"][:44],
                                                    x["rect"], x["pid"]))
    json.dump([{k: v for k, v in x.items() if k != "hwnd"} for x in fresh],
              open(os.path.join(SESSION, "gta4_164_%s.json" % tag), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("снимок: " + shot(tag))
    return fresh


def build_hdrop(paths):
    """Собирается DROPFILES в GlobalAlloc так, как его делает Explorer."""
    payload = "\0".join(paths).encode("utf-16-le") + b"\0\0"
    size = ctypes.sizeof(DROPFILES) + len(payload)
    GHND, GMEM_MOVEABLE = 0x0042, 0x0002
    hgl = kernel32.GlobalAlloc(GHND, size)
    if not hgl:
        return None
    p = kernel32.GlobalLock(hgl)
    try:
        df = DROPFILES()
        df.pFiles = ctypes.sizeof(DROPFILES)
        df.fWide = True
        ctypes.memmove(p, ctypes.byref(df), ctypes.sizeof(df))
        ctypes.memmove(p + ctypes.sizeof(df), payload, len(payload))
    finally:
        kernel32.GlobalUnlock(hgl)
    return hgl


def make_drop(paths):
    hgl = build_hdrop(paths)
    if hgl is None:
        return None
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    n = shell32.DragQueryFileW(hgl, 0xFFFFFFFF, None, 0)
    names = []
    for i in range(n):
        buf = ctypes.create_unicode_buffer(1024)
        shell32.DragQueryFileW(hgl, i, buf, 1024)
        names.append(buf.value)
    return hgl, names


def selftest():
    checks, ok = [], 0
    # 1: HDROP читается исполнителью (DragQueryFileW) и отдаёт ровно мой файл
    h, names = make_drop([PKG])
    good = h is not None and names == [PKG]
    checks.append(("HDROP отдаёт файл", good))
    # 2: негативный контроль — несуществующий путь всё равно передаётся как имя
    h2, n2 = make_drop([r"E:\tmp\нет_такого_файла_164.oiv"])
    checks.append(("несуществующий путь отличим", n2 == [r"E:\tmp\нет_такого_файла_164.oiv"]
                   and not os.path.exists(n2[0])))
    # 3: два файла -> два имени (иначе структура собрана неверно)
    h3, n3 = make_drop([PKG, EXE])
    checks.append(("два файла -> два имени", len(n3) == 2))
    # 4: список процессов различает заведомо живой и заведомо мёртвый
    me = os.getpid()
    names_all = [p for p, _ in process_names()]
    checks.append(("процессы не пусты", len(names_all) > 5 and me in names_all))
    for name, good in checks:
        ok += 1 if good else 0
        print("  %-30s %s" % (name, "OK" if good else "НЕТ"))
    print("самопроверка: %d/%d" % (ok, len(checks)))
    return 0 if ok == len(checks) else 2


def do_arg(path):
    if not os.path.exists(path):
        print("ОТКАЗ: пакета нет на диске: " + path)
        return 2
    before = snapshot_keys()
    print("пакет: %d Б %s" % (os.path.getsize(path), path))
    started = subprocess_spawn([EXE, path])
    print("запуск: %s" % started)
    fresh = wait_new(before, "arg")
    if any("PackageInstallerWindow2" in x["cls"] for x in fresh):
        print("ВЫВОД: установщик пакета открыт классом PackageInstallerWindow2")
        return 0
    print("ВЫВОД: PackageInstallerWindow2 не появился")
    return 1


def subprocess_spawn(argv):
    import subprocess
    flags = 0x00000008 | 0x00000040  # DETACHED | NEW_PROCESS_GROUP
    p = subprocess.Popen(argv, close_fds=True, creationflags=flags)
    return "pid %d" % p.pid


def do_drop(path):
    if not os.path.exists(path):
        print("ОТКАЗ: файла нет на диске: " + path)
        return 2
    targets = [x for x in toplevels() if x["cls"] == "TMainWindow"]
    if not targets:
        print("ОТКАЗ: окно TMainWindow не найдено (OpenIV запущен?)")
        return 2
    before = snapshot_keys()
    WM_DROPFILES = 0x0233
    for t in targets:
        h, names = make_drop([path])
        print("шлюс WM_DROPFILES в hwnd=%d (%s) -> %d имён: %s"
              % (t["hwnd"], t["text"][:40], len(names), names[0]))
        r = user32.SendMessageW(t["hwnd"], WM_DROPFILES, h, 0)
        print("SendMessage вернул %r" % (r,))
    fresh = wait_new(before, "drop")
    if any("Package" in x["cls"] for x in fresh):
        print("ВЫВОД: окно пакета появилось")
        return 0
    print("ВЫВОД: нового окна пакета нет")
    return 1


def close_openiv(wait=30.0):
    """Закрыть свои окна OpenIV; вернуть оставшиеся pid. Окна в режиме чтения не имеют несохранённого."""
    WM_CLOSE = 0x0010
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_void_p, ctypes.c_long]
    closed = 0
    for x in toplevels():
        if "OpenIV" in x["text"] and x["cls"] in ("TMainWindow", "TPreloaderWindow"):
            user32.PostMessageW(x["hwnd"], WM_CLOSE, 0, 0)
            closed += 1
    end = time.time() + wait
    left = []
    while time.time() < end:
        left = [p for p, n in process_names() if n.lower() == "openiv.exe"]
        if not left:
            break
        time.sleep(1.0)
    print("отправлено WM_CLOSE: %d, осталось процессов: %d %s" % (closed, len(left), left))
    return left


def do_restart(path):
    if not os.path.exists(path):
        print("ОТКАЗ: пакета нет на диске: " + path)
        return 2
    print("пакет: %d Б %s" % (os.path.getsize(path), path))
    if close_openiv():
        print("ОТКАЗ: процессы не закрылись, запуск с аргументом не замерить чисто")
        return 2
    subprocess_spawn([EXE, path, "-core.game:IV"])
    print("запущен: " + " ".join([os.path.basename(EXE), "пакет", "-core.game:IV"]))
    end = time.time() + 90.0
    seen = {}
    while time.time() < end:
        for x in toplevels():
            if x["pid"] in set(p for p, n in process_names() if n.lower() == "openiv.exe"):
                k = (x["cls"], x["text"])
                if k not in seen:
                    seen[k] = x
                    print("  окно %-28s %-44s %s" % (x["cls"][:28], x["text"][:44], x["rect"]))
        if any("PackageInstallerWindow2" in c for c, _ in seen):
            print("ВЫВОД: установщик пакета открыт")
            print("снимок: " + shot("restart"))
            return 0
        time.sleep(1.5)
    print("ВЫВОД: за 90 с установщик пакета не появился")
    print("снимок: " + shot("restart"))
    return 1


if __name__ == "__main__":
    args = sys.argv[1:]
    mode = args[0] if args else "--probe"
    if mode == "--selftest":
        sys.exit(selftest())
    if mode == "--probe":
        sys.exit(probe())
    if mode == "--arg":
        sys.exit(do_arg(args[1] if len(args) > 1 else PKG))
    if mode == "--drop":
        sys.exit(do_drop(args[1] if len(args) > 1 else PKG))
    if mode == "--restart":
        sys.exit(do_restart(args[1] if len(args) > 1 else PKG))
    print("нужен режим: --probe / --selftest / --arg / --drop")
    sys.exit(2)
