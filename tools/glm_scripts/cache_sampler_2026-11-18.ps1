<#
.SYNOPSIS
    Сэмплер состояния стенда поверх точки: свободная RAM, жёсткие fault-ы движка, чтения D:.
.DESCRIPTION
    Пишет CSV раз в IntervalSec секунд, пока не появится файл-сентинел Stop. Запускается
    фоном из носителя cache_shift_probe. Win32_PerfFormattedData_PerfProc_Process::PageFaults
    в Windows - это СЧЁТЧИК ЖЁСТКИХ fault-ов (страниц,Read с диска), а process I/O счётчики
    mmap-чтений не видят (проверено 08.11), поэтому берём PageFaults + ReadBytes тома D:.
    PageFaults пишется кумулятивно - разность первого и последнего снимка даёт итог точки.
#>
param(
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Stop,
    [int]$IntervalSec = 2
)
"ts,freemib,strata,pid,pagefaults,workingset_mib,d_read_bps,d_queue" | Set-Content -LiteralPath $Out -Encoding UTF8
while (-not (Test-Path -LiteralPath $Stop)) {
    $ts = Get-Date -Format 'HH:mm:ss'
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    # ЦЕЛОЕ число МиБ: Round(x, 1) при русской локали склеится через -f как "27839,7" и
    # сдвинет все колонки CSV (проверено 18.11 на смоке).
    $freeMib = if ($os) { [int][math]::Round($os.FreePhysicalMemory / 1KB) } else { '' }
    $d = Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name='1 D:'" -ErrorAction SilentlyContinue
    $dRead = if ($d) { $d.ReadBytesPersec } else { '' }
    $dQueue = if ($d) { $d.CurrentDiskQueue } else { '' }
    $procs = @(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -Filter "Name LIKE 'strata%'" -ErrorAction SilentlyContinue)
    if ($procs.Count -eq 0) {
        Add-Content -LiteralPath $Out -Value (('{0},{1},<нет движка>,,,,{2},{3}' -f $ts, $freeMib, $dRead, $dQueue))
    }
    foreach ($p in $procs) {
        $ws = [int][math]::Round($p.WorkingSet / 1MB)
        Add-Content -LiteralPath $Out -Value (('{0},{1},{2},{3},{4},{5},{6},{7}' -f `
            $ts, $freeMib, $p.Name, $p.IDProcess, $p.PageFaults, $ws, $dRead, $dQueue))
    }
    Start-Sleep -Seconds $IntervalSec
}
