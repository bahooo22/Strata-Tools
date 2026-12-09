#Requires -Version 7.0
<#
.SYNOPSIS
    Один прогон: чем сейчас занято железо, что дала сборка второго цикла, где стоят ветки.
.DESCRIPTION
    Носитель ничего не чинит и не запускает - только снимает snapshot состояния, чтобы решить,
    можно ли идти в шаг 2 (сборка) / шаг 3 (живность) или ещё рано. Коды: 0 - пути сборки есть
    и карта свободна (можно в шаг 3); 1 - карта или RAM заняты чужим прогоном; 2 - входов нет
    (нет ни сборки, ни доступа к nvidia-smi) и решение по этому снимку не принимается.
#>
[CmdletBinding()]
param([switch]$Json)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Engine = 'C:\Projects\Strata-3060Ti\engine'
$Kit    = 'C:\Projects\Strata-3060Ti\llama-kit'
$Store  = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$StrataBuild = 'F:\tmp\sync1636-build-strata'
$LlamaBin    = 'F:\tmp\sync1636-build-llama\bin'
$KitLog = Join-Path $Store 'kit502-local-build.log'

function Out2([string]$t) { Write-Host $t }
$rows = @()

Out2 '=== процессы, держящие GPU/RAM ==='
$procs = @(Get-Process | Where-Object { $_.Name -match '^(strata-q36|strata|llama-server|llama-cli|python)$' } |
    Select-Object Id, Name, @{n = 'RAM_GiB'; e = { [math]::Round($_.WorkingSet64 / 1GB, 2) } })
if ($procs.Count -eq 0) { Out2 '  ни одного из strata-q36/strata/llama-server/llama-cli/python' }
foreach ($p in $procs) { Out2 ("  PID {0,-7} {1,-14} RAM {2} ГиБ" -f $p.Id, $p.Name, $p.RAM_GiB) }

Out2 '=== nvidia-smi: кто на карте ==='
# 16.11: на этом драйвере колонка used_memory отвечает «[N/A]» - объём не измеряется, но сам факт
# строки означает «на карте есть чужой compute-процесс». Голый [int] на таком поле падал с
# InvalidArgument и печатал «итого занято 0 MiB» - ложное «свободно». Различать три случая.
$smi = & nvidia-smi.exe '--query-compute-apps=pid,used_memory' '--format=csv,noheader,nounits' 2>&1 | Out-String
$smirc = $LASTEXITCODE
if ($smirc -ne 0) { Out2 "  ОТКАЗ ЗОНДА: nvidia-smi rc=$smirc, вывод: $($smi.Trim())"; $cardKnown = $false }
else {
    $cardKnown = $true
    $rows = @($smi -split "`r?`n" | Where-Object { $_.Trim() -ne '' })
    $usedMiB = 0; $naRows = 0
    foreach ($r in $rows) {
        $f = @($r -split ',')
        if ($f.Count -ge 2 -and $f[1].Trim() -match '^\d+$') { $usedMiB += [int]$f[1].Trim() } else { $naRows++ }
    }
    if ($rows.Count -eq 0) { Out2 '  карта свободна (ни одного compute-процесса)' }
    foreach ($r in $rows) { Out2 ("  {0}" -f $r.Trim()) }
    $tot = & nvidia-smi.exe --query-gpu=memory.total --format=csv,noheader,nounits 2>&1 | Out-String
    Out2 ("  строк {0}, из них без объёма ([N/A]) {1}, просуммировано {2} MiB, ёмкость карты {3} MiB" -f `
        $rows.Count, $naRows, $usedMiB, $tot.Trim())
    if ($rows.Count -gt 0 -and $naRows -eq $rows.Count) {
        Out2 '  объём не измерен (весь вывод [N/A]) - «не состоялась» по байтам, но по числу процессов: карта ЗАНЯТА'
    }
}

# [int](Get-CimInstance ...).Prop - это приведение CIM-объекта к int, а не поля: съём давал 0 ГиБ.
$os = Get-CimInstance Win32_OperatingSystem
$freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
$totalRam = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
Out2 ("=== RAM: свободно {0} ГиБ из {1} ===" -f $freeRam, $totalRam)

Out2 '=== свободный диск на местах сборки ==='
foreach ($d in @('C:', 'D:', 'E:', 'F:')) {
    # Get-PSDrive ищет по имени БЕЗ двоеточия (-Name 'C:' даёт пустой результат, а не ошибку),
    # поэтому берём DriveInfo: он же различает «диска нет» (DirectoryNotFoundException).
    try {
        $di = [System.IO.DriveInfo]::new($d)
        Out2 ("  {0} свободно {1,7:N1} ГиБ из {2:N1} ({3})" -f $d, ($di.TotalFreeSpace / 1GB), ($di.TotalSize / 1GB), $di.DriveType)
    } catch { Out2 "  диск $d недоступен: $($_.Exception.Message)" }
}

Out2 '=== сборка второго цикла ==='
$haveStrata = $true
foreach ($b in @('strata-q36.exe', 'strata.exe', 'strata_kq.dll')) {
    $p = Join-Path $StrataBuild $b
    if (Test-Path -LiteralPath $p) {
        $i = Get-Item -LiteralPath $p
        Out2 ("  есть {0,-16} {1,12:N0} Б  изменён {2:yyyy-MM-dd HH:mm:ss}" -f $b, $i.Length, $i.LastWriteTime)
    } else { Out2 ("  НЕТ   {0}" -f $b); $haveStrata = $false }
}
$LlamaFiles = @('llama-server.exe', 'llama-server-impl.dll', 'ggml-cuda.dll', 'ggml-base.dll', 'llama.dll')
$haveLlama = $true
if (-not (Test-Path -LiteralPath $LlamaBin)) { Out2 "  НЕТ каталога $LlamaBin" ; $haveLlama = $false }
else {
    foreach ($b in $LlamaFiles) {
        $p = Join-Path $LlamaBin $b
        if (Test-Path -LiteralPath $p) {
            $i = Get-Item -LiteralPath $p
            Out2 ("  есть {0,-22} {1,12:N0} Б  изменён {2:yyyy-MM-dd HH:mm:ss}" -f $b, $i.Length, $i.LastWriteTime)
        } else { Out2 ("  НЕТ   {0}" -f $b); $haveLlama = $false }
    }
}

Out2 '=== журнал kit502 в хранилище ==='
if (-not (Test-Path -LiteralPath $KitLog)) { Out2 "  НЕТ $KitLog" }
else {
    $k = Get-Content -LiteralPath $KitLog -Raw -Encoding UTF8
    $cyc2 = ($k -match 'sync1636')
    Out2 ("  размер {0} Б, упоминаний sync1636: {1}, итог «собрано и доказано»: {2}" -f `
        (Get-Item -LiteralPath $KitLog).Length, $(if ($cyc2) { 'ЕСТЬ' } else { 'нет (журнал первого цикла)' }), ($k -match 'собрано и доказано'))
    Out2 ("  хвост: {0}" -f ((($k -split "`r?`n" | Where-Object { $_ -ne '' }) | Select-Object -Last 3) -join ' / '))
}

Out2 '=== головы веток ==='
foreach ($t in @(
    @{ r = $Engine; l = 'main';         remote = 'origin'; rb = 'main' },
    @{ r = $Kit;    l = 'kit-all-sync'; remote = 'fork';   rb = 'kit-all-sync' },
    @{ r = $Kit;    l = 'master';       remote = 'fork';   rb = 'master' })) {
    $tip = git -C $t.r rev-parse --short $t.l 2>$null
    $ahead = git -C $t.r rev-list --count "$($t.remote)/$($t.rb)..$($t.l)" 2>$null
    $dirty = @(git -C $t.r status --porcelain).Count
    Out2 ("  {0,-14} tip={1,-10} ahead {2,-4} относительно {3}/{4}, грязных файлов {5}" -f `
        $t.l, $tip, $ahead, $t.remote, $t.rb, $dirty)
}

Out2 ''
Out2 '=== вердикт ==='
$busy = ($procs.Count -gt 0 -and $cardKnown -and $rows.Count -gt 0)
if (-not $cardKnown) { Out2 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ: занятость карты не измерена'; exit 2 }
if ($rows.Count -gt 0) { Out2 'занято: на карте есть compute-процессы - в GPU-прогон идти нельзя'; exit 1 }
if (-not ($haveStrata -and $haveLlama)) { Out2 'сборок второго цикла нет - шаг 2 не проходил, в шаг 3 идти не с чем'; exit 1 }
if ($freeRam -lt 24) { Out2 ("RAM свободно {0:N1} ГиБ (< 24) - llama-нога на CPU не влезет" -f $freeRam); exit 1 }
Out2 'можно в шаг 3: карта свободна, обе сборки на месте, RAM хватает'; exit 0
