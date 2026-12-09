<#
    Очередь 7 вечера 16.11 - подбор осей СТРАТА-НОГИ для трёх оставшихся семейств.

    Дыра того же класса, что и очередь 6: шаг 3 плана требует «по 5 точек на модель» для
    каждой модели, а в очередях стояли свипы только двух семейств (heretic-q4km - очередь 2
    стадия 2, kat-iq4xs - стадия 3). Для heretic-q5km, huihui-q5km и kat-q5km подбор не был
    запланирован ни в одном носителе.

    Очередь СПЯЩЕЙ: перед каждой стадией ждёт, пока на стенде не останется процессов ни
    очередей 1-6, ни движков. Шаг 3 требует «меры качества - на отобранном лучшем наборе
    параметров», поэтому кодовая очередь (8) ждёт именно эту.
    Вызов: powershell -File queue_tune_strata_rest_2026-11-16.ps1
    Проверка без стенда: powershell -File queue_tune_strata_rest_2026-11-16.ps1 -Check
    Только стадии: ... -DryRun
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [int]$WaitHours = 48,
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py",
    [string]$OutDir = "E:\tmp\grid16"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$queueLog = Join-Path $logDir "queue7-tune-strata.log"
$stages = [ordered]@{}
$results = [System.Collections.Generic.List[object]]::new()
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

function Log([string]$Message) {
    Add-Content -LiteralPath $queueLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Get-StandBusy {
    # Полный список меток: носитель, движки, сервер и ВСЕ спящие очереди вечера. Очередь не
    # должна проснуться на минуту между стадиями соседней очереди и встать с ней в один порт.
    $marks = @(
        "grid16_run_2026-11-16.py",
        "live_strata.py",
        "needle_run.py",
        "llama-server",
        "strata-q36.exe",
        "queue_step1_step2_2026-11-16.ps1",
        "queue_step3plus_2026-11-16.ps1",
        "queue_step5_code_2026-11-16.ps1",
        "queue_llama_backfill_2026-11-16.ps1",
        # Связь «эта очередь ждёт llama-подбор» убрана 16.11 18:43: по шагу 3 плана Страта-нога
        # идёт ПЕРЕД llama-ногой, так что теперь очередь 6 ждёт эту. Обратная стрелка дала бы
        # взаимную блокировку двух планировщиков подбора.
        "queue_ladder_q4km_now_2026-11-16.ps1",
        "queue_iq4xs_tail_2026-11-16.ps1")
    # Зонд - общий и инлайновый: дочерний powershell содержит текст запроса в своей командной
    # строке и совпадает со всеми метками, то есть всегда даёт «занято» (мерка -
    # stand_probe_2026-11-16.ps1 -SelfTest). Свой PID исключается внутри общего зонда.
    $rows = Get-StandBusyRows -Marks $marks
    if ($null -eq $rows) {
        # Зонд не состоялся - не «стенд свободен». Продолжение дало бы два прогона на одной карте.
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
    # 2>&1 в перенаправлении PowerShell пишет обе ветки в ОДИН поток: код -First 30 берёт первые
    # строки (загрузку модели), а не хвост с FATAL. Собираю список и режу его сам.
    & $python -X utf8 $Carrier @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue)
    $tail = @($lines | Select-Object -Last 30)
    $spent = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    $results.Add([pscustomobject]@{Stage=$Name;Rc=$rc;Minutes=$spent})
    Log ("      rc={0} за {1} мин, лог: {2} ({3} строк)" -f $rc, $spent, $stageLog, $lines.Count)
    if ($rc -ne 0) {
        foreach ($line in $tail) { if ($line.ToString().Trim()) { Log "        | $line" } }
        Log "        стадия НЕ удалась - очередь продолжает следующие (каждая клетка append-only)"
    }
}

# Формат комбинаций: att|super, контрольная - att|super|reserve (parse_combo в носителе,
# --tune-combos по умолчанию = первые пять). Объявлено ДО ветки -Check: иначе стадии шли бы
# с пустым значением и молча переснимали только дефолтную решётку без контроля reserve.
$combos = @("256|4", "512|4", "128|4", "256|8", "256|1", "256|4|1024")

# ---------------------------------------------------------------- гейт без GPU
if ($Check) {
    # Проверка состава НЕ должна запускать носитель: 16.11 ветка -Check была не написана,
    # и вызов ушёл в стадии (носитель отверг формат комбинаций на разборе, rc=2, GPU не тронут).
    Log ""
    Log "=== ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    foreach ($f in @($Carrier)) {
        if (-not (Test-Path -LiteralPath $f)) { Log "  нет носителя: $f"; $bad++ }
    }
    if (-not (Test-Path -LiteralPath $OutDir)) { Log "  нет каталога профилей: $OutDir"; $bad++ }
    foreach ($c in $combos) {
        $parts = $c.Split('|')
        $notDigits = @($parts | Where-Object { $_ -notmatch '^\d+$' })
        if ($parts.Count -lt 2 -or $parts.Count -gt 3 -or $notDigits.Count -gt 0) {
            Log "  битая комбинация: $c"; $bad++
        }
    }
    Log ("  комбинаций: {0} (5 решётки att|super + 1 контроль reserve)" -f $combos.Count)
    foreach ($fam in @("heretic-q5km", "huihui-q5km", "kat-q5km")) {
        $p = Join-Path $OutDir "grid16-$fam-160k-L160k.json"
        $q = Join-Path $OutDir "grid16-$fam-160k.json"
        $ok = (Test-Path -LiteralPath $p) -or (Test-Path -LiteralPath $q)
        Log ("  профиль 160k {0,-13}: {1}" -f $fam, $(if ($ok) { "есть" } else { "нет - подбор поднимет его сам через make_profile" }))
    }
    $busy = Get-StandBusy
    Log ("  зонд занятости: {0}" -f $(if ($busy.Count -eq 0) { "стенд свободен" } else { "стенд занят, строк $($busy.Count)" }))
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

# ---------------------------------------------------------------- тела стадий
$fams = @("heretic-q5km", "huihui-q5km", "kat-q5km")
foreach ($fam in $fams) {
    $busy = Get-StandBusy
    $dl = [DateTime]::Now.AddHours($WaitHours)
    while ($busy.Count -gt 0) {
        if ([DateTime]::Now -gt $dl) { Log "  ожидание стенда дольше $WaitHours ч - подбор $fam не снят"; exit 3 }
        Start-Sleep -Seconds 240
        $busy = Get-StandBusy
    }
    $rc = Invoke-Stage -Name "подбор Страта 160k: $fam" -LogName "queue7-tune-$fam-strata.log" -Tail @(
        "--run", $fam, "--tune", "--legs", "strata", "--windows", "160k",
        "--tune-combos", ($combos -join ","),
        "--tag", "tune", "--keep-going", "--max-minutes", "90")
    if ($rc -ne 0) { Log "  Подбор $fam не удался - иглы и код пойдут на базовых осях (точки tag=tune в JSONL есть, вердикта нет)" }
}
Log ""
Log "Подбор Страта трёх семейств завершён; артефакт мер - grid16-2026-11-16.jsonl с tag=tune."

Log ""
Log "=== Сводка очереди 7 ==="
foreach ($r in $results) { Log ("  {0,-44} rc={1,-4} {2} мин" -f $r.Stage, $r.Rc, $r.Minutes) }
Log ("всего {0} стадий, часов {1:N2}" -f $results.Count, $stopwatch.Elapsed.TotalHours)
if (@($results | Where-Object { $_.Rc -ne 0 -and $_.Rc -ne 'dry' }).Count -gt 0) { exit 1 }
exit 0
