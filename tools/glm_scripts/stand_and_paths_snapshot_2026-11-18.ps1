<#
    Снимок состояния для указания «стоять на замерах скорости до 21:20».

    Только чтение: ни GPU, ни файлов не касается. Отвечает на три вопроса одним прогоном:
      1) который час и сколько осталось до 21:20;
      2) кто живёт на машине из съёмочного (движки, планировщики, компиляторы, клиенты GPU) -
         чтобы «стой» не означало «у меня ещё что-то крутится и портит часы»;
      3) где реально лежат сборки v2 (носитель путей + фактические каталоги), потому что
         engine\build-api-v2 перемещён, а три носителя всё ещё ссылаются на старое имя.

    Вызов: powershell -File stand_and_paths_snapshot_2026-11-18.ps1
    Коды: 0 -速度-съёмки нет; 1 - есть живой движок или планировщик съёмки (надо останавливать);
          2 - зонд не состоялся.
#>
param(
    [string]$Deadline = "21:20",
    [string]$Bdf = "E:\tmp\grid16\build-dir.txt",
    [string]$Prof = "E:\tmp\grid16",
    [int]$CmdLen = 200
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$now = Get-Date
Write-Output ("сейчас: {0}  ({1:HH:mm}, {1:yyyy-MM-dd})" -f $now.Kind, $now)

$parts = $Deadline -split ":"
$dl = $now.Date.AddHours([int]$parts[0]).AddMinutes([int]$parts[1])
if ($now -lt $dl) {
    Write-Output ("до {0} ещё {1:N0} мин - стоять" -f $Deadline, [int](New-TimeSpan -Start $now -End $dl).TotalMinutes)
} else {
    Write-Output ("дедлайн {0} уже пройден {1:N0} мин назад" -f $Deadline, [int](New-TimeSpan -Start $dl -End $now).TotalMinutes)
}

$shootMarks = @("strata-q36.exe", "llama-server", "grid16_run_2026-11-16.py", "live_strata.py",
               "needle_run.py", "code_exec_2026-11-16.py", "serve.server",
               "queue_eng1636_frame_2026-11-17.ps1", "queue_ladder_rest_2026-11-16.ps1",
               "queue_needles_rest_2026-11-16.ps1", "queue_code_grid_2026-11-16.ps1",
               "queue_gap_refill_2026-11-17.ps1", "grid16_v2_compare_2026-11-18.ps1",
               "moe_v2_iter_2026-11-18.ps1")
$rows = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
          Where-Object { $_.CommandLine } |
          ForEach-Object {
            $cl = $_.CommandLine; if ($cl.Length -gt 200) { $cl = $cl.Substring(0, 200) }
            "{0}|{1}|{2}" -f $_.ProcessId, $_.Name, $cl
          })
if ($rows.Count -eq 0) {
    Write-Output "ЗОНД НЕ СОСТОЯЛСЯ :: список процессов пустой"
    exit 2
}
Write-Output ""
Write-Output "== живые съёмочные процессы (метка | pid | хвост команды) =="
$hits = @()
foreach ($m in $shootMarks) {
    foreach ($r in @($rows | Where-Object { $_ -like "*$m*" })) {
        $p = $r -split '\|', 3
        $hits += ("  {0,-42} {1,-7} {2}" -f $m, $p[0], $p[2])
    }
}
if ($hits.Count -eq 0) { Write-Output "  ни одного - скорость-съёмка не идёт" }
else { $hits | Sort-Object -Unique | ForEach-Object { Write-Output $_ } }

Write-Output ""
Write-Output "== компиляторы (это твоя сборка, не моя съёмка) =="
foreach ($n in @("nvcc", "cicc", "ptxas", "cl", "ninja", "cmake")) {
    $c = @(Get-Process -Name $n -ErrorAction SilentlyContinue).Count
    if ($c -gt 0) { Write-Output ("  {0,-8} {1}" -f $n, $c) }
}

Write-Output ""
Write-Output "== клиенты GPU (nvidia-smi) =="
try {
    $smi = & nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $smi) { Write-Output "  вычислительных клиентов нет (rc=$LASTEXITCODE)" }
    else { foreach ($l in @($smi -split "`r?`n")) { if ($l.Trim()) { Write-Output "  $l" } } }
} catch { Write-Output "  nvidia-smi не ответил" }

Write-Output ""
Write-Output "== носитель путей ($Bdf) =="
if (Test-Path -LiteralPath $Bdf) {
    foreach ($l in @(Get-Content -LiteralPath $Bdf -Encoding UTF8)) {
        if (-not $l.Trim()) { continue }
        $v = ($l -split "=", 2)[1]
        $ok = if ($v -and (Test-Path -LiteralPath $v.Trim())) { "ЕСТЬ" } else { "НЕТ" }
        Write-Output ("  {0,-58} {1}" -f $l.Trim(), $ok)
    }
} else { Write-Output "  файла нет" }

Write-Output ""
Write-Output "== где реально лежат сборки v2 =="
foreach ($p in @("C:\Projects\Strata-3060Ti\engine\build-api-v2",
                 "C:\Projects\Strata-3060Ti\engine\build-api-v2-stale-2026-11-18",
                 "C:\Projects\Strata-3060Ti\engine-v2\build-api-v2")) {
    if (-not (Test-Path -LiteralPath $p)) { Write-Output ("  {0}  НЕТ КАТАЛОГА" -f $p); continue }
    $exe = @(Get-ChildItem -LiteralPath $p -Recurse -Depth 2 -Filter "strata-q36.exe" -ErrorAction SilentlyContinue)
    if ($exe.Count -eq 0) { Write-Output ("  {0}  есть, exe не найден (глубина 2)" -f $p) }
    else {
        foreach ($e in $exe) {
            Write-Output ("  {0}  exe {1}  {2:N0} Б  {3:MM-dd HH:mm:ss}" -f $p, $e.FullName, $e.Length, $e.LastWriteTime)
        }
    }
}

Write-Output ""
Write-Output "== профили подбора (grid16-best-*) и максимумов (maxwin) в $Prof =="
Write-Output ("  best: {0}   maxwin: {1}" -f @(Get-ChildItem -LiteralPath $Prof -Filter "grid16-best-*.json" -ErrorAction SilentlyContinue).Count,
              @(Get-ChildItem -LiteralPath $Prof -Filter "grid16-*maxwin*.json" -ErrorAction SilentlyContinue).Count)

exit $(if ($hits.Count -eq 0) { 0 } else { 1 })
