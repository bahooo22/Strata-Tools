#Requires -Version 7.0
<#
.SYNOPSIS
    Ждёт двух независимых событий: бинарники сборки sync1636 (открывает гейт маркеров) и
    освобождение GPU (открывает живость). Печатает по одной строке на каждое событие.
.DESCRIPTION
    События разделены сознательно: гейт маркеров (patch_markers.py --bin) меряет файлы и не трогает
    карту, поэтому его можно снимать, пока соседка держит GPU-прогон. Живость - нет.
    Строки вывода - канон для монитора: «БИНАРНИКИ-ГОТОВЫ ...» и «КАРТА-СВОБОДНА ...», каждая ровно
    один раз. Выход - когда оба напечатаны или истёк -MaxMinutes.
#>
[CmdletBinding()]
param(
    [int]$Seconds = 60,
    [int]$MaxMinutes = 240,
    # Контроль самого себя: печатает текущий вердикт по обоим признакам и выходит, не дожидаясь.
    [switch]$Once
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$StrataBuild = 'F:\tmp\sync1636-build-strata'
$LlamaBin    = 'F:\tmp\sync1636-build-llama\bin'
$Need = @((Join-Path $StrataBuild 'strata-q36.exe'), (Join-Path $StrataBuild 'strata.exe'),
          (Join-Path $StrataBuild 'strata_kq.dll'), (Join-Path $LlamaBin 'llama-server.exe'),
          (Join-Path $LlamaBin 'llama-server-impl.dll'), (Join-Path $LlamaBin 'ggml-cuda.dll'),
          (Join-Path $LlamaBin 'llama.dll'))

function Get-BinState {
    $miss = @($Need | Where-Object { -not (Test-Path -LiteralPath $_) })
    if ($miss.Count -eq $Need.Count) { return 'бинарников нет ни одного' }
    if ($miss.Count -gt 0) { return ('не хватает {0} из {1}: {2}' -f $miss.Count, $Need.Count, (($miss | ForEach-Object { Split-Path $_ -Leaf }) -join ' ')) }
    $sizes = @($Need | ForEach-Object { '{0}={1:N0}' -f (Split-Path $_ -Leaf), (Get-Item -LiteralPath $_).Length })
    return ('все {0} файлов на месте: {1}' -f $Need.Count, ($sizes -join ' '))
}

function Get-CardState {
    $p = @(Get-Process | Where-Object { $_.Name -match '^(strata-q36|strata|llama-server|llama-cli)$' })
    if ($p.Count -gt 0) {
        return ('занято: {0}' -f (($p | ForEach-Object { '{0} PID {1} RAM {2:N1} ГиБ' -f $_.Name, $_.Id, ($_.WorkingSet64 / 1GB) }) -join ' | '))
    }
    $smi = & nvidia-smi.exe '--query-compute-apps=pid,used_memory' '--format=csv,noheader,nounits' 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { return "зонд nvidia-smi не ответил (rc=$LASTEXITCODE)" }
    $rows = @($smi -split "`r?`n" | Where-Object { $_.Trim() -ne '' })
    if ($rows.Count -gt 0) { return ('на карте compute-процессы: {0}' -f ($rows -join ' | ')) }
    $os = Get-CimInstance Win32_OperatingSystem
    $free = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
    if ($free -lt 24) { return ("карта пуста, но RAM свободно {0} ГиБ (< 24) - llama-нога на CPU не влезет" -f $free) }
    return ("свободно: процессов движков нет, карта пуста, RAM {0} ГиБ" -f $free)
}

$binDone = $false; $cardDone = $false
$sw = [System.Diagnostics.Stopwatch]::StartNew()
while ($true) {
    $bin = Get-BinState
    if (-not $binDone -and $bin -like 'все *') { Write-Host ("БИНАРНИКИ-ГОТОВЫ {0} [{1:HH:mm:ss}] - можно снимать гейт маркеров, GPU не нужен" -f $bin, (Get-Date)); $binDone = $true }
    $card = Get-CardState
    if (-not $cardDone -and $card -like 'свободно*') { Write-Host ("КАРТА-СВОБОДНА {0} [{1:HH:mm:ss}] - можно идти в живой прогон шага 3" -f $card, (Get-Date)); $cardDone = $true }
    if ($Once) { Write-Host ("бинарники: {0}" -f $bin); Write-Host ("карта: {0}" -f $card); exit 0 }
    if ($binDone -and $cardDone) { exit 0 }
    if ($sw.Elapsed.TotalMinutes -gt $MaxMinutes) {
        Write-Host ("ТАЙМАУТ {0} мин: бинарники=«{1}», карта=«{2}»" -f $MaxMinutes, $bin, $card); exit 3
    }
    Start-Sleep -Seconds $Seconds
}
