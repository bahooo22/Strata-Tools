#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Состояние машины в момент съёмки: свободная RAM, загрузка CPU, топ процессов, компиляторы.

Зачем: tg Страты на 64k упала с 19,1 до 13,5 на ТОМ ЖЕ exe (носитель байт-в-байт тот же,
баннеры идентичны), а pp - с 1347 до 1044. У гибрид-экспертов Страты decode идёт
"4 CPU threads", поэтому виновник обязан быть виден в загрузке CPU/RAM, а не в коде.
Мера печатает то, что было бы честнее записать в заметку прогона рядом с pp/tg.

rc: 0 - машина свободна (нет компиляторов, CPU < 25 %); 1 - есть competing-процессы
    или CPU выше порога (съёмка в это время не сопоставима с базой);
    3 - powershell не ответил (мера не состоялась).
"""
from __future__ import annotations
import subprocess
import sys

PS = r"""
$ErrorActionPreference='SilentlyContinue'
$os = Get-CimInstance Win32_OperatingSystem
$tot = [math]::Round($os.TotalVisibleMemorySize/1MB, 2)
$free = [math]::Round($os.FreePhysicalMemory/1MB, 2)
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
Write-Output ("RAMTOTAL={0}" -f $tot)
Write-Output ("RAMFREE={0}" -f $free)
Write-Output ("CPULOAD={0}" -f $cpu)
foreach ($g in Get-CimInstance Win32_VideoController) {
  Write-Output ("GPU|{0}|{1}|{2}" -f $g.Name, $g.DriverVersion, $g.DriverDate.ToString("yyyy-MM-dd"))
}
Write-Output ("BOOT={0}" -f (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString("yyyy-MM-dd HH:mm:ss"))
Get-Process | Sort-Object -Property @{Expression={$_.WorkingSet64}} -Descending | Select-Object -First 12 |
  ForEach-Object { Write-Output ("PROC|{0}|{1}" -f $_.ProcessName, [math]::Round($_.WorkingSet64/1MB, 2)) }
foreach ($n in 'cl','msbuild','ninja','link','cmake','cicc','ptxas','nvcc','cc1plus','python','node','pwsh','powershell') {
  $c = @(Get-Process -Name $n -ErrorAction SilentlyContinue).Count
  Write-Output ("COMP|{0}|{1}" -f $n, $c)
}
foreach ($n in 'strata-q36','llama-server','strata-serve','strata_cli') {
  foreach ($pr in @(Get-Process -Name $n -ErrorAction SilentlyContinue)) {
    Write-Output ("ENGINE|{0}|{1}" -f $pr.ProcessName, [math]::Round($pr.WorkingSet64/1MB, 2))
  }
}
"""


def run() -> dict[str, list[tuple[str, float]]] | None:
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS],
                           capture_output=True, text=True, timeout=120)
    except Exception as e:
        print(f"powershell недоступен: {e}")
        return None
    if p.returncode not in (0,):
        print(f"powershell rc={p.returncode}: {p.stderr.strip()[:200]}")
    out: dict[str, object] = {"scalar": [], "proc": [], "comp": [], "gpu": [], "boot": "", "engine": []}
    for line in p.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("PROC|"):
            _, name, mb = line.split("|")
            out["proc"].append((name, float(mb.replace(",", "."))))
        elif line.startswith("ENGINE|"):
            _, name, mb = line.split("|")
            out["engine"].append((name, float(mb.replace(",", "."))))
        elif line.startswith("COMP|"):
            _, name, n = line.split("|")
            out["comp"].append((name, int(n)))
        elif line.startswith("GPU|"):
            _, name, ver, date = line.split("|")
            out["gpu"].append((name, ver, date))
        elif line.startswith("BOOT="):
            out["boot"] = line.split("=", 1)[1]
        elif "=" in line:
            k, v = line.split("=", 1)
            # ru-локаль powershell печатает десятичную запятую, например 31,87
            try:
                out["scalar"].append((k, float(v.replace(",", "."))))
            except ValueError:
                out["scalar"].append((k, v))
    return out if out["scalar"] else None


MIN_FREE_GIB = 4.0


def main() -> int:
    global MIN_FREE_GIB
    for _a in sys.argv[1:]:
        if _a.startswith("--min-free-gib="):
            MIN_FREE_GIB = float(_a.split("=", 1)[1])
    data = run()
    if data is None:
        print("ОТКАЗ: мера не состоялась (powershell не дал данных)")
        return 3
    sc = dict(data["scalar"])
    total, free = sc.get("RAMTOTAL", 0.0), sc.get("RAMFREE", 0.0)
    load = sc.get("CPULOAD", -1.0)
    print(f"RAM: всего {total:.2f} ГиБ, свободно {free:.2f} ГиБ "
          f"({(total - free) / total * 100:.1f} % занято)" if total else "RAM: нет данных")
    print(f"CPU: загрузка {load:.0f} %")
    print("видеоконтроллеры (драйвер и его дата):")
    for name, ver, date in data["gpu"]:
        print(f"  {name:<28} драйвер {ver:<16} дата {date}")
    print(f"загрузка ОС: {data['boot']}")
    print("\nтоп процессов по рабочему набору (МиБ):")
    for name, mb in data["proc"]:
        print(f"  {name:<24} {mb:>10.2f}")
    busy = [(n, c) for n, c in data["comp"] if c and n in
            ('cl', 'msbuild', 'ninja', 'link', 'cmake', 'cicc', 'ptxas', 'nvcc', 'cc1plus')]
    print("\nкомпиляция/сборка:", ", ".join(f"{n}={c}" for n, c in busy) or "нет")
    for n, c in data["comp"]:
        if n in ('python', 'node', 'pwsh', 'powershell') and c:
            print(f"  скрипты: {n}={c}")
    verdict_ok = not busy and (load < 25 or load < 0)
    # Два канала, которые раньше пропускались: живой движок-сосед (держит десятки ГиБ
    # рабочего набора и VRAM) и остаток свободной RAM перед стартом точки.
    reasons = [f"сборка: {n}={c}" for n, c in busy]
    if load >= 25:
        reasons.append(f"загрузка ЦП {load:.0f} %")
    squatters = list(data["engine"])
    if squatters:
        reasons.append("живой движок: " + ", ".join(f"{n} {mb:.0f} МиБ" for n, mb in squatters))
    if total and free < MIN_FREE_GIB:
        reasons.append(f"свободно RAM {free:.2f} ГиБ меньше порога {MIN_FREE_GIB:.1f}")
    verdict_ok = not reasons
    print("\nвердикт:", "машина свободна - съёмка сопоставима с базой" if verdict_ok
          else "машина занята - съёмка несравнима с базой: " + "; ".join(reasons))
    return 0 if verdict_ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
