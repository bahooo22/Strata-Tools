<#
    Очередь 13: добор клеток рамки, оставшихся без штампа сборки.

    Основание (замер 17.11 10:11): ветка рамки в grid16_run_2026-11-16.py писала запись в файл
    сама, минуя emit, поэтому точки heretic-q5km strata 64k/80k/96k/128k легли без поля build
    (pp 1220.1/1118.7/1074.8/929.8, rc=0). Покрытие считает такую запись прежней сборкой:
    клетка выглядит пустой на текущем движке, а лесенка не находит базу рамки. Носитель
    починен - обе записи рамки идут через emit, - но живой процесс очереди 12 держит код,
    загруженный при старте, и его текущая стадия доснимается уже без штампа.

    Стадия одна: носитель с --skip-covered переснимает ТОЛЬКО клетки без чистой меры текущей
    сборки, поэтому закрытые клетки GPU повторно не тратят. Очередь спящая и идёт ПОСЛЕДНЕЙ:
    ждёт, пока не останется ни одного планировщика 12/9/5/8 и ни одного носителя, иначе добор
    встал бы в один порт с рамкой, лесёнкой, иглами или кодом.

    Вызов: powershell -File queue_gap_refill_2026-11-17.ps1
    Проверка без стенда: powershell -File queue_gap_refill_2026-11-17.ps1 -Check
    Расписание без прогона: powershell -File queue_gap_refill_2026-11-17.ps1 -DryRun
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [int]$WaitHours = 72,
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py",
    [string]$Coverage = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid_build_coverage_2026-11-17.py",
    [string]$FamsCsv = "heretic-q5km,huihui-q5km,kat-q5km,kat-iq4xs"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session"
$queueLog = Join-Path $logDir "queue13-gap-refill.log"
$results = [System.Collections.Generic.List[object]]::new()
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$Wins = @("64k", "80k", "96k", "128k", "160k")
$Fams = @($FamsCsv -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })

function Log([string]$Message) {
    Add-Content -LiteralPath $queueLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Get-StandBusy {
    # Имена планировщиков обязательны: добор идёт последним, а не в паузе между чужими стадиями.
    # Цикла нет - ни одна из очередей 12/9/5/8 имени этой очереди в своих метках не держит.
    $marks = @(
        "grid16_run_2026-11-16.py",
        "live_strata.py",
        "needle_run.py",
        "code_exec_2026-11-16.py",
        "llama-server",
        "strata-q36.exe",
        "queue_eng1636_frame_2026-11-17.ps1",
        "queue_ladder_rest_2026-11-16.ps1",
        "queue_needles_rest_2026-11-16.ps1",
        "queue_code_grid_2026-11-16.ps1")
    $rows = Get-StandBusyRows -Marks $marks
    if ($null -eq $rows) {
        return , @("  ЗОНД НЕ СОСТОЯЛСЯ :: инлайновый CIM-запрос не вернул список процессов")
    }
    return , @($rows | ForEach-Object {
        $p = $_ -split '\|', 4
        $tail = $p[3]
        if ($tail.Length -gt 140) { $tail = $tail.Substring(0, 140) }
        "  {0} {1} {2}  {3}" -f $p[0], $p[1], $p[2], $tail
    })
}

function Wait-Stand([string]$Why) {
    $busy = Get-StandBusy
    $dl = [DateTime]::Now.AddHours($WaitHours)
    while ($busy.Count -gt 0) {
        if ([DateTime]::Now -gt $dl) {
            Log "  ожидание стенда дольше $WaitHours ч - $Why не снят (это НЕ мера)"; return $false
        }
        Start-Sleep -Seconds 240
        $busy = Get-StandBusy
    }
    return $true
}

function Invoke-Stage([string]$Name, [string]$LogName, [string[]]$Tail) {
    $stageLog = Join-Path $logDir $LogName
    if ($DryRun) { Log "  DRY $Name  ::  $($Tail -join ' ')"; $results.Add([pscustomobject]@{Stage=$Name;Rc='dry';Minutes=0}); return 0 }
    Log ("[{0}] СТАДИЯ: {1}" -f $sw.Elapsed.ToString('hh\:mm\:ss'), $Name)
    $t0 = Get-Date
    $py = if (Test-Path $Python) { $Python } else { "python" }
    & $py -X utf8 $Carrier @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue)
    $spent = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    $results.Add([pscustomobject]@{Stage=$Name;Rc=$rc;Minutes=$spent})
    Log ("      rc={0} за {1} мин, лог: {2} ({3} строк)" -f $rc, $spent, $stageLog, $lines.Count)
    if ($rc -ne 0) {
        foreach ($line in @($lines | Select-Object -Last 20)) { if ($line.ToString().Trim()) { Log "        | $line" } }
    }
    return $rc
}

if ($Check) {
    Log ""
    Log "=== ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    foreach ($f in @($Carrier, $Coverage, $Python)) {
        if (-not (Test-Path -LiteralPath $f)) { Log "  нет файла: $f"; $bad++ }
    }
    Log ("  семейства добора: {0}" -f ($Fams -join ", "))
    Log ("  окна: {0}; метка repeat, --skip-covered (только клетки без чистой меры)" -f ($Wins -join "/"))
    $busy = Get-StandBusy
    Log ("  зонд занятости: {0}" -f $(if ($busy.Count -eq 0) { "стенд свободен" } else { "занято строк $($busy.Count)" }))
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log ("=== Очередь 13: добор клеток без штампа сборки, старт {0} ===" -f (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))
if (-not (Wait-Stand "добор клеток")) {
    Log "  стенд не освободился - добор НЕ снят (это НЕ мера)"
    exit 2
}
foreach ($leg in @("strata", "llama")) {
    Invoke-Stage -Name ("добор {0}: {1}" -f $leg, ($Fams -join ",")) `
                 -LogName ("queue13-refill-{0}.log" -f $leg) `
                 -Tail @("--run", ($Fams -join ","), "--windows", ($Wins -join ","), "--legs", $leg,
                         "--reps", "1", "--tag", "repeat", "--skip-covered", "--keep-going") | Out-Null
}

# Итог добора меряется покрытием, а не словами очереди: сколько клеток осталось без чистой
# меры текущей сборки и сколько записей легло без поля build.
if (-not $DryRun) {
    $covLog = Join-Path $logDir "queue13-coverage-after.log"
    $py = if (Test-Path $Python) { $Python } else { "python" }
    & $py -X utf8 $Coverage *> $covLog
    $cov = @(Get-Content -LiteralPath $covLog -Encoding utf8 -ErrorAction SilentlyContinue)
    foreach ($line in @($cov | Where-Object { $_ -match 'клеток без чистой меры|записей без поля build' })) {
        Log ("  покрытие после добора: {0}" -f $line.Trim())
    }
}

Log ""
Log "=== Сводка очереди 13 ==="
foreach ($r in $results) { Log ("  {0,-52} rc={1,-4} {2} мин" -f $r.Stage, $r.Rc, $r.Minutes) }
Log ("всего {0} стадий, часов {1:N2}" -f $results.Count, $sw.Elapsed.TotalHours)
if (@($results | Where-Object { $_.Rc -ne 0 -and $_.Rc -ne 'dry' }).Count -gt 0) { exit 1 }
exit 0