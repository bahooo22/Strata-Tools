<#
.SYNOPSIS
    Диагностика пустых каналов сэмплера: имена процесса Страты в PerfProc и экземпляров тома D: в PerfDisk.
.DESCRIPTION
    Смоук 18.11 21:57 и первая фаза cache-w1 показали, что колонки pagefaults и d_read_bps
    остались пустыми: фильтр "Name='1 D:'" ничего не вернул, а "Name LIKE 'strata%'" не поймал
    движок во время живого прогона. Скрипт печатает РЕАЛЬНЫЕ имена экземпляров обоих классов,
    чтобы фильтр можно было починить по факту, а не на глаз.
#>
$ErrorActionPreference = 'Continue'
Write-Host '=== Win32_PerfFormattedData_PerfDisk_PhysicalDisk: имена экземпляров ==='
try {
    $disks = @(Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -ErrorAction Stop)
    foreach ($d in $disks) { Write-Host ("  [{0}] read={1} queue={2}" -f $d.Name, $d.ReadBytesPersec, $d.CurrentDiskQueue) }
} catch { Write-Host ('  ошибка_query: ' + $_.Exception.Message) }

Write-Host '=== то же для Volume ==='
try {
    $vols = @(Get-CimInstance Win32_PerfFormattedData_PerfDisk_LogicalDisk -ErrorAction Stop)
    foreach ($v in $vols) { Write-Host ("  [{0}] read={1}" -f $v.Name, $v.ReadBytesPersec) }
} catch { Write-Host ('  ошибка_query: ' + $_.Exception.Message) }

Write-Host '=== Win32_PerfFormattedData_PerfProc_Process: процессы с подстрокой strat/llama/python ==='
try {
    $procs = @(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -ErrorAction Stop)
    Write-Host ('  всего экземпляров: ' + $procs.Count)
    $hits = @($procs | Where-Object { $_.Name -match '(?i)strat|llama|python' })
    foreach ($p in $hits) { Write-Host ("  [{0}] pid={1} faults={2} ws={3}" -f $p.Name, $p.IDProcess, $p.PageFaults, $p.WorkingSet) }
    Write-Host ('  совпадений: ' + $hits.Count)
} catch { Write-Host ('  ошибка_query: ' + $_.Exception.Message) }

Write-Host '=== Living-процессы (Win32_Process) для сравнения имён ==='
foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name LIKE '%strata%' OR Name LIKE '%python%'" -ErrorAction SilentlyContinue)) {
    Write-Host ("  pid={0} name={1}" -f $p.ProcessId, $p.Name)
}
