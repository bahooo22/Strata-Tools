#Requires -Version 7.0
<#
.SYNOPSIS
    Живость второго цикла сборки: чей прогон, какой этап, что уже появилось в каталогах sync1636-*.

.DESCRIPTION
    Исправление меры sync1802: там журнал искался в Store, а kit502 пишет живой журнал в $WorkDir
    (E:\tmp\sync1636\kit502-local-build.log, см. kit502_local_full_build_2026-11-14.ps1:44), и копия
    в хранилище появляется только в конце. Процесс носителя искался по шаблону 'kit502_local_full_build',
    тогда как обёртка sync1636_step2_build вызывает носитель оператором '&' в том же pwsh.
    Коды: 0 - прогон жив и продвигается; 1 - прогон мёртв, а финального журнала нет; 2 - входа нет.
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Log = 'E:\tmp\sync1636\kit502-local-build.log'
Write-Host '=== 1. владелец прогона (командные строки) ==='
$own = @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^(pwsh|bash|cmd)\.exe$' -and $_.CommandLine -match 'sync1636|kit502'
    })
if ($own.Count -eq 0) { Write-Host '  ни одного процесса с sync1636/kit502 в командной строке' }
foreach ($p in $own) {
    Write-Host ("  pid {0} {1}, старт {2:HH:mm:ss}" -f $p.ProcessId, $p.Name, $p.CreationDate)
    Write-Host ("    {0}" -f $p.CommandLine.Substring(0, [Math]::Min(200, $p.CommandLine.Length)))
}

Write-Host ''
Write-Host '=== 2. живой журнал прогона ==='
if (-not (Test-Path -LiteralPath $Log)) {
    # kit502 создаёт журнал в $WorkDir не в самом начале, поэтому отсутствующий файл - не провал меры:
    # дальше всё равно видны процессы и свежие файлы в деревьях сборки.
    Write-Host "  журнала ещё нет ($Log) - читаю процессы и свежие файлы"
} else {
    $i = Get-Item -LiteralPath $Log
    $ageMin = [math]::Round(((Get-Date) - $i.LastWriteTime).TotalMinutes, 1)
    Write-Host ("  {0:N0} Б, изменён {1:HH:mm:ss} ({2} мин назад)" -f $i.Length, $i.LastWriteTime, $ageMin)
    Get-Content -LiteralPath $Log -Tail 15 | ForEach-Object { Write-Host "    | $_" }
}

Write-Host ''
Write-Host '=== 3. компиляторы и их родитель ==='
$kids = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(nvcc|cicc|ptxas|cl|link|ninja|cmake|gcc|cudafe_both)' })
$gr = $kids | Group-Object -Property Name | Sort-Object Name
if ($gr.Count -eq 0) { Write-Host '  ни одного компилятора' }
foreach ($g in $gr) { Write-Host ("  {0,-14} {1}" -f $g.Name, $g.Count) }
$parentIds = @($kids | ForEach-Object { $_.ParentProcessId } | Sort-Object -Unique)
foreach ($pp in $parentIds) {
    $ppp = Get-CimInstance Win32_Process -Filter "ProcessId=$pp" -ErrorAction SilentlyContinue
    if ($ppp) {
        $cl = $ppp.CommandLine
        if ($cl -and $cl.Length -gt 150) { $cl = $cl.Substring(0, 150) + '…' }
        Write-Host ("    родитель pid {0}: {1} | {2}" -f $ppp.ProcessId, $ppp.Name, $cl)
    }
}

Write-Host ''
Write-Host '=== 4. что уже есть в деревьях сборки (свежайшие 6 записей на каталог) ==='
foreach ($d in 'F:\tmp\sync1636-build-strata', 'F:\tmp\sync1636-build-llama', 'F:\tmp\sync1636-dist') {
    if (-not (Test-Path -LiteralPath $d)) { Write-Host "  каталога нет: $d"; continue }
    $all = @(Get-ChildItem -LiteralPath $d -Recurse -File -Force -ErrorAction SilentlyContinue)
    Write-Host ("  {0}: файлов {1}, суммарно {2:N1} МиБ" -f $d, $all.Count, (($all | Measure-Object -Property Length -Sum).Sum / 1MB))
    $all | Sort-Object -Property LastWriteTime -Descending | Select-Object -First 6 | ForEach-Object {
        Write-Host ("    {1:dd.MM HH:mm:ss}  {0,12:N0} Б  {2}" -f $_.Length, $_.LastWriteTime, $_.Name)
    }
}

Write-Host ''
$mine = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'sync1636_step2_build' })
Write-Host ("  мой носитель (sync1636_step2_build) жив: {0}" -f $(if ($mine.Count) { 'да' } else { 'нет' }))
$fin = $null
if (Test-Path -LiteralPath $Log) {
    $fin = Select-String -LiteralPath $Log -Pattern 'собрано и доказано' -SimpleMatch -ErrorAction SilentlyContinue
}
if ($fin) { Write-Host '=== ИТОГ: в журнале есть строка «собрано и доказано» (прогон завершён) ==='; exit 0 }
if ($mine.Count -eq 0 -and $kids.Count -eq 0) { Write-Host '=== ИТОГ: прогон мёртв, финала нет — разбираться ==='; exit 1 }
Write-Host '=== ИТОГ: прогон жив, финала ещё нет ==='
exit 0
