<#
    Очередь 8 вечера 16.11 - КОДОВЫЕ МЕРЫ по полной ширине шага 5 плана.

    Дыра того же класса, что и очереди 4-7: план требует
      - близость к fp32-эталону (code_probe через code_exec --mode probe) на ВСЕХ пяти окнах
        рамки трёх coder-моделей = 15 клеток;
      - pass/fail (exec) по одной точке на модель, максимум старый И новый.
    В прежней очереди 3 стояли только 3 exec-точки и одна probe-клетка (kat-iq4xs 64k), а сама
    очередь была запущена раньше, чем появился подбор Страта для трёх семейств (очередь 7):
    план требует «меры качества - на отобранном лучшем наборе параметров». Поэтому очередь 3
    остановлена (PID 8840, ни одной стадии снято не было) и заменена этой.

    Порядок ожидания: Страта-подбор трёх семейств (7) -> лесенка четырёх семейств (9) ->
    кодовые меры. exec-точка «новый максимум» читает grid16-<fam>-maxwin.json, поэтому очередь
    обязана идти ПОСЛЕ лесенки, иначе вместо нового окна снялся бы прежний 160k.
    Очередь СПЯЩЕЙ: перед стадией ждёт, пока на стенде не останется ни одного процесса очередей
    1-7 и ни одного движка.
    Вызов: powershell -File queue_code_grid_2026-11-16.ps1
    Проверка без стенда: powershell -File queue_code_grid_2026-11-16.ps1 -Check
    Расписание без прогона: powershell -File queue_code_grid_2026-11-16.ps1 -DryRun
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [int]$WaitHours = 72,
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py",
    [string]$CodeExec = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\code_exec_2026-11-16.py",
    [string]$OutDir = "E:\tmp\grid16"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$queueLog = Join-Path $logDir "queue8-code-grid.log"
$results = [System.Collections.Generic.List[object]]::new()
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

# Перечень coder-моделей пользователя (шапка решений плана). heretic-* кода не снимают.
$Coder = @("huihui-q5km", "kat-q5km", "kat-iq4xs")
$Frame = @("64k", "80k", "96k", "128k", "160k")
$OldMax = "160k"

function Log([string]$Message) {
    Add-Content -LiteralPath $queueLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

function Get-MaxWindow([string]$Fam) {
    # Новое окно берём из профиля лесенки, а не из памяти: без профиля максимум остаётся 160k.
    $p = Join-Path $OutDir "grid16-$Fam-maxwin.json"
    if (Test-Path -LiteralPath $p) {
        $w = (Get-Content -LiteralPath $p -Raw -Encoding utf8 | ConvertFrom-Json).max_window
        if ($w) { return [string]$w }
    }
    return $OldMax
}

. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Get-StandBusy {
    $marks = @(
        "grid16_run_2026-11-16.py",
        "live_strata.py",
        "needle_run.py",
        "code_exec_2026-11-16.py",
        "llama-server",
        "strata-q36.exe",
        "queue_step1_step2_2026-11-16.ps1",
        "queue_step3plus_2026-11-16.ps1",
        "queue_step5_code_2026-11-16.ps1",
        "queue_llama_backfill_2026-11-16.ps1",
        "queue_needles_rest_2026-11-16.ps1",
        "queue_tune_llama_2026-11-16.ps1",
        "queue_tune_strata_rest_2026-11-16.ps1",
        "queue_ladder_rest_2026-11-16.ps1",
        "queue_ladder_q4km_now_2026-11-16.ps1",
        "queue_iq4xs_tail_2026-11-16.ps1")
    # Зонд - общий и инлайновый (мерка - stand_probe_2026-11-16.ps1 -SelfTest): дочерний
    # powershell совпадает со всеми метками в собственном CommandLine и давал вечное «занято».
    $rows = Get-StandBusyRows -Marks $marks
    if ($null -eq $rows) {
        return , @("  ЗОНД НЕ СОСТОЯЛСЯ :: инлайновый CIM-запрос не вернул список процессов")
    }
    $formatted = @($rows | ForEach-Object {
        $p = $_ -split '\|', 4
        $tail = $p[3]
        if ($tail.Length -gt 140) { $tail = $tail.Substring(0, 140) }
        "  {0} {1} {2}  {3}" -f $p[0], $p[1], $p[2], $tail
    })
    if ($formatted.Count -gt 8) { $formatted = $formatted[0..7] + @("  ... всего $($formatted.Count)") }
    return , $formatted
}

function Invoke-Stage([string]$Name, [string]$LogName, [string[]]$Tail) {
    $stageLog = Join-Path $logDir $LogName
    if ($DryRun) { Log "  DRY $Name"; $results.Add([pscustomobject]@{Stage=$Name;Rc='dry';Minutes=0}); return }
    Log ("[{0}] СТАДИЯ: {1}" -f $stopwatch.Elapsed.ToString('hh\:mm\:ss'), $Name)
    $t0 = Get-Date
    $python = if (Test-Path $Python) { $Python } else { "python" }
    & $python -X utf8 $CodeExec @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue)
    $spent = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    $results.Add([pscustomobject]@{Stage=$Name;Rc=$rc;Minutes=$spent})
    Log ("      rc={0} за {1} мин, лог: {2} ({3} строк)" -f $rc, $spent, $stageLog, $lines.Count)
    if ($rc -ne 0) {
        foreach ($line in @($lines | Select-Object -Last 30)) { if ($line.ToString().Trim()) { Log "        | $line" } }
        Log "        стадия НЕ удалась - очередь продолжает следующие (каждая клетка в журнал уже записана)"
    }
}

# ---------------------------------------------------------------- гейт без GPU
if ($Check) {
    Log ""
    Log "=== ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    foreach ($f in @($Carrier, $CodeExec)) {
        if (-not (Test-Path -LiteralPath $f)) { Log "  нет носителя: $f"; $bad++ }
    }
    if (-not (Test-Path -LiteralPath $OutDir)) { Log "  нет каталога профилей: $OutDir"; $bad++ }
    foreach ($fam in $Coder) {
        $new = Get-MaxWindow $fam
        Log ("  {0,-13} старое {1} / новое {2}  (профиль лесенки: {3})" -f `
             $fam, $OldMax, $new, (Test-Path -LiteralPath (Join-Path $OutDir "grid16-$fam-maxwin.json")))
    }
    foreach ($win in $Frame) {
        $hit = @(Get-ChildItem -LiteralPath $OutDir -Filter "grid16-*-$win.json" -ErrorAction SilentlyContinue |
                 Where-Object { $_.Name -match "-($($Coder -join '|'))-" })
        $prof = @(Get-ChildItem -LiteralPath $OutDir -Filter "grid16-*.json" -ErrorAction SilentlyContinue |
                  Where-Object { $_.Name -like "*-$win*" })
        Log ("  окно {0,-5} профилей с таким окном в имени: {1}" -f $win, $prof.Count)
        if ($prof.Count -eq 0) { $bad++ }
    }
    $python = if (Test-Path $Python) { $Python } else { "python" }
    $help = & $python -X utf8 $CodeExec --dry-run --mode probe --run ($Coder -join ",") --window 64k 2>&1
    Log "  dry-run probe 64k rc=${LASTEXITCODE}:"
    foreach ($line in @($help | Select-Object -First 8)) { if ($line.ToString().Trim()) { Log "        | $line" } }
    $busy = Get-StandBusy
    Log ("  зонд занятости: {0}" -f $(if ($busy.Count -eq 0) { "стенд свободен" } else { "стенд занят, строк $($busy.Count)" }))
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log "=== Очередь 8: кодовые меры, старт $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) ==="

# ---------------------------------------------------------------- probe: 15 клеток
foreach ($win in $Frame) {
    $busy = Get-StandBusy
    if ($busy.Count -gt 0) {
        Log "  ожидание стенда (probe $win): в списке $(@($busy | Where-Object { $_ -like '  *' }).Count) процесса"
        foreach ($b in $busy) { Log $b }
    }
    $dl = [DateTime]::Now.AddHours($WaitHours)
    while ($true) {
        $busy = Get-StandBusy
        if ($busy.Count -eq 0) { break }
        if ([DateTime]::Now -gt $dl) {
            Log "  ожидание стенда дольше $WaitHours ч - очередь завершается БЕЗ стадий (не путать с мерой)"; exit 3
        }
        Start-Sleep -Seconds 240
    }
    $rc = Invoke-Stage -Name "probe $win (три coder)" -LogName "queue8-probe-$win.log" -Tail @(
        "--mode", "probe", "--run", ($Coder -join ","), "--window", $win,
        "--keep-going", "--tag", "code")
    if ($rc -ne 0) { Log "  probe $win не закрыт полностью - клетки с rc!=0 остаются без числа" }
}

# ---------------------------------------------------------------- exec: старый и новый максимум
foreach ($win in (@($OldMax) + ($Coder | ForEach-Object { Get-MaxWindow $_ } | Where-Object { $_ -ne $OldMax } | Select-Object -Unique))) {
    $busy = Get-StandBusy
    $dl = [DateTime]::Now.AddHours($WaitHours)
    while ($busy.Count -gt 0) {
        if ([DateTime]::Now -gt $dl) { Log "  ожидание стенда дольше $WaitHours ч - exec $win не снят"; exit 3 }
        Start-Sleep -Seconds 240
        $busy = Get-StandBusy
    }
    $rc = Invoke-Stage -Name "exec $win (три coder)" -LogName "queue8-exec-$win.log" -Tail @(
        "--mode", "exec", "--run", ($Coder -join ","), "--window", $win,
        "--keep-going", "--tag", "code")
    if ($rc -ne 0) { Log "  exec $win не закрыт полностью - pass_rate по части моделей отсутствует" }
}

Log ""
Log "=== Сводка очереди 8 ==="
foreach ($r in $results) { Log ("  {0,-34} rc={1,-4} {2} мин" -f $r.Stage, $r.Rc, $r.Minutes) }
Log ("всего {0} стадий, часов {1:N2}" -f $results.Count, $stopwatch.Elapsed.TotalHours)
if (@($results | Where-Object { $_.Rc -ne 0 -and $_.Rc -ne 'dry' }).Count -gt 0) { exit 1 }
exit 0
