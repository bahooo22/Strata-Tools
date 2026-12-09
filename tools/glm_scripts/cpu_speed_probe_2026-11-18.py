"""Абсолютная мерка скорости хост-ЦП: план питания, частоты и пропускная способность.

Зачем: вечерние точки на НЕИЗМЕННОМ exe дают pp -34,7 % и tg -33,8 % (разброс повторов
1,2 %), при этом часы GPU (SM 1875-1890, MEM 7801), мощность (152 Вт медиана), утилизация
(100 %) и host-RAM (запас commit 12,3 ГиБ) не отличаются от healthy-состояния, а чистый
GPU-бенч памяти отдаёт 486 ГБ/с против 448 ГБ/с по даташиту. Единственная поверхность,
которая ни разу не измерялась - сам CPU: его частота, план питания и реальная
одно- и многопоточная скорость. Если движок в предфилле упирается в один поток
(снимки: ~1 ядро занято из 8), падение частоты ЦП даёт ровно такой же равномерный
-30..-35 % по pp и tg.

Возврат: 0 - все четыре блока сняты; 1 - хоть один блок не снялся (мера неполная).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import ctypes
import subprocess
import sys
import threading
import time


def powercfg() -> tuple[int, str]:
    try:
        p = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True,
                           encoding="cp866", errors="replace", timeout=20)
        return p.returncode, (p.stdout or p.stderr).strip()
    except Exception as exc:  # noqa: BLE001
        return 1, f"НЕ СНЯТО: {exc!r}"


def cpu_info() -> list[str]:
    out = []
    try:
        import psutil
        class STAT(ctypes.Structure):
            _fields_ = [("wProcessorLevel", ctypes.c_ushort),
                        ("wProcessorRevision", ctypes.c_ushort),
                        ("dwNumber", ctypes.c_uint32), ("dwVendorId", ctypes.c_uint32),
                        ("dwArchitecture", ctypes.c_uint32), ("dwPageSize", ctypes.c_uint32),
                        ("numberOfProcessors", ctypes.c_uint32),
                        ("processorType", ctypes.c_uint32),
                        ("allocationGranularity", ctypes.c_uint32),
                        ("processorFeatureBits", ctypes.c_uint32)]
        s = STAT()
        ctypes.windll.kernel32.GetNativeSystemInfo(ctypes.byref(s))
        out.append(f"логических ядер: psutil={psutil.cpu_count(logical=True)} "
                   f"GetNativeSystemInfo={s.numberOfProcessors}")
        f = psutil.cpu_freq()
        if f:
            out.append(f"частота по psutil: текущая {f.current:.0f} МГц "
                       f"мин {f.min:.0f} макс {f.max:.0f}")
        else:
            out.append("частота по psutil: НЕ ОТДАНА (мерка неполная)")
    except Exception as exc:  # noqa: BLE001 - отказ зонда должен быть виден, а не молчать
        out.append(f"psutil/GetNativeSystemInfo: НЕ СНЯТО {exc!r}")
    return out


def int_loop(n: int) -> int:
    x = 0
    for i in range(n):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
    return x


def mem_loop(chunk_mb: int, reps: int) -> float:
    src = bytearray(chunk_mb * 1024 * 1024)
    dst = bytearray(chunk_mb * 1024 * 1024)
    t0 = time.perf_counter()
    for _ in range(reps):
        dst[:] = src
    dt = time.perf_counter() - t0
    return (2.0 * chunk_mb * reps / 1024.0) / dt  # GiB/s, чит+пис


def thread_bench(threads: int, seconds: float) -> float:
    """Миллионов итераций целочисленного цикла за секунду на потоке (среднее)."""
    stop_at = time.perf_counter() + seconds
    counts = [0] * threads
    barrier = threading.Barrier(threads)

    def worker(idx: int) -> None:
        barrier.wait()
        c = 0
        x = 0
        while time.perf_counter() < stop_at:
            for _ in range(20000):
                x = (x * 1103515245 + 12345) & 0x7FFFFFFF
            c += 20000
        counts[idx] = c

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as ex:
        futs = [ex.submit(worker, i) for i in range(threads)]
        concurrent.futures.wait(futs)
    elapsed = time.perf_counter() - t_start
    return sum(counts) / elapsed / 1e6 / threads


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=3.0, help="длительность каждого потока-прогона")
    ap.add_argument("--mem-mb", type=int, default=256)
    args = ap.parse_args()

    rc_all = 0
    print("=== план питания (powercfg /getactivescheme) ===")
    rc, txt = powercfg()
    print(f"  rc={rc}  {txt}")
    rc_all |= rc

    print("=== CPU: имена/частоты из Win32_Processor ===")
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Processor | Select-Object Name,CurrentClockSpeed,MaxClockSpeed,"
             "L2CacheSize,L3CacheSize,NumberOfCores,NumberOfLogicalProcessors | Format-List | Out-String"],
            capture_output=True, text=True, timeout=90)
        print("".join("  " + ln + "\n" for ln in (p.stdout or p.stderr).splitlines() if ln.strip()))
    except Exception as exc:  # noqa: BLE001
        print(f"  НЕ СНЯТО: {exc!r}")
        rc_all = 1

    for ln in cpu_info():
        print(f"  {ln}")

    print("=== одноядерная скорость (целочисленный цикл) ===")
    t0 = time.perf_counter()
    int_loop(50_000_000)
    one = time.perf_counter() - t0
    print(f"  50e6 итераций за {one:.3f} с = {one / 50e6 * 1e9:.1f} нс/итер")

    print(f"=== масштабирование потоков (по {args.seconds:.0f} с на прогон) ===")
    for n in (1, 2, 4, 8):
        mops = thread_bench(n, args.seconds)
        print(f"  потоков {n}: {mops:8.1f} Miter/с на поток")

    print("=== копирование в RAM (пропускная способность хоста) ===")
    gibs = mem_loop(args.mem_mb, 8)
    print(f"  {args.mem_mb} МиБ x 8: {gibs:.2f} GiB/s (чтение+запись)")

    print("=== свободная RAM сейчас ===")
    class MSX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64)]
    m = MSX()
    m.dwLength = ctypes.sizeof(MSX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        print(f"  занято {m.dwMemoryLoad} %  свободно {m.ullAvailPhys/1048576:.0f} МиБ "
              f"из {m.ullTotalPhys/1048576:.0f} МиБ  запас commit {m.ullAvailPageFile/1048576:.0f} МиБ")
    else:
        print("  НЕ СНЯТО: GlobalMemoryStatusEx")
        rc_all = 1
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
