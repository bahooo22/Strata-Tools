<#
    Очередь 9 вечера 16.11 - ЛЕСЕНКА ВВЕРХ для четырёх семейств с D: SSD.

    Дыра того же класса, что и очереди 4-8: шаг 4 плана говорит «первая модель - kat-iq4xs»
    (она стоит стадией 3 в очереди 2) и «Остальные четыре семейства: ступени до 224k
    включительно». Для heretic-q4km, heretic-q5km, huihui-q5km и kat-q5km лесенка не была
    запланирована ни в одном носителе, значит колонка «новое окно» в сводной таблице осталась
    бы пустой ровно у четырёх моделей из пяти.

    Ступени: шаг 10240 (10k), не больше 6 ступеней над 160k - то есть до 223840, что и есть
    измеренный 11.11 проходимый верх 224k. Годность ступени решает носитель (pp >= 200,
    tg >= 10, горячая точка <= 15 мин); серия останавливается на первом нарушении, а
    последний годный максимум фиксируется профилем grid16-<fam>-maxwin.json с tag=ladder.

    Очередь СПЯЩЕЙ: перед стадией ждёт, пока на стенде не останется процессов очередей 1-7
    и ни одного движка. Кодовая очередь 8 ждёт эту, чтобы exec-точка «новый максимум»
    снималась уже после фиксации максимума, а не по прежнему 160k.
    Вызов: powershell -File queue_ladder_rest_2026-11-16.ps1
    Проверка без стенда: powershell -File queue_ladder_rest_2026-11-16.ps1 -Check
    Расписание без прогона: powershell -File queue_ladder_rest_2026-11-16.ps1 -DryRun
#>
param(
    [switch]$Check,
    [switch]$Force,
    [switch]$DryRun,
    [int]$WaitHours = 72,
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py",
    [string]$OutDir = "E:\tmp\grid16",
    [string]$FamsCsv = ""
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$queueLog = Join-Path $logDir "queue9-ladder-rest.log"
$results = [System.Collections.Generic.List[object]]::new()
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

# Состав 17.11: kat-iq4xs вернулась (очередь 11 мертва - её гейт ждёт сигнал от мёртвой
# очереди 10), heretic-q4km исключена: модель переехала на G: HDD, числа несопоставимы
# с SSD-семействами (указание пользователя).
$Fams = @("kat-q5km", "huihui-q5km", "heretic-q5km", "kat-iq4xs")
if ($FamsCsv) {
    $Fams = @($FamsCsv -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}
$Step = "10240"
$Limit = "6"

function Log([string]$Message) {
    Add-Content -LiteralPath $queueLog -Encoding utf8 -Value $Message
    Write-Host $Message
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
        "queue_tune_llama_2026-11-16.ps1",
        "queue_tune_strata_rest_2026-11-16.ps1",
        # Приоритетная лесёнка q4km - очередь 10 - и хвост kat-iq4xs - очередь 11 - идут ВПЕРЁД
        # этой очереди: без их имён в метках три планировщика лесёнок просыпаются в одну минуту
        # после освобождения стенда и грузят три модели 19-21 ГиБ одновременно.
        "queue_ladder_q4km_now_2026-11-16.ps1",
        "queue_iq4xs_tail_2026-11-16.ps1",
        # Очередь 12 (рамка на движке repeat) в своих метках спящие планировщики 5/8/9 НЕ держит,
        # а эта очередь держала только носители: в паузе между её стадиями оба гейта видели
        # свободный стенд и поднимали две модели 19-21 ГиБ разом. Имя планировщика 12 закрывает
        # паузу; цикла нет - очередь 12 имени этой очереди в метках не держит.
        "queue_eng1636_frame_2026-11-17.ps1")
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
    if ($DryRun) { Log "  DRY $Name"; $results.Add([pscustomobject]@{Stage=$Name;Rc='dry';Minutes=0}); return }
    Log ("[{0}] СТАДИЯ: {1}" -f $stopwatch.Elapsed.ToString('hh\:mm\:ss'), $Name)
    $t0 = Get-Date
    $python = if (Test-Path $Python) { $Python } else { "python" }
    & $python -X utf8 $Carrier @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue)
    $spent = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    $results.Add([pscustomobject]@{Stage=$Name;Rc=$rc;Minutes=$spent})
    Log ("      rc={0} за {1} мин, лог: {2} ({3} строк)" -f $rc, $spent, $stageLog, $lines.Count)
    if ($rc -ne 0) {
        foreach ($line in @($lines | Select-Object -Last 30)) { if ($line.ToString().Trim()) { Log "        | $line" } }
        Log "        стадия НЕ удалась - очередь продолжает следующие (ступени append-only)"
    }
}

# Свежесть подбора. Лесенка берёт оси из grid16-best-<fam>-strata.json (grid16_run:1308).
# Best kat-iq4xs датирован 16.11 19:03 и снят на sync1622: носитель путей переключён на sync1636
# в 22:12:50, а время exe (16.11 15:46) смену дерева не отражает - возраст файла тут не признак.
# Свежий подбор = чистая мера подбора этого семейства на ТЕКУЩЕЙ сборке в журнале съёмочных дней.
function Get-StrataBuildTag {
    $sd = "F:\tmp\sync1622-build-strata"
    $bdf = Join-Path $OutDir "build-dir.txt"
    if (Test-Path -LiteralPath $bdf) {
        foreach ($l in @(Get-Content -LiteralPath $bdf -Encoding utf8)) {
            $parts = $l.Trim() -split '=', 2
            if ($parts.Count -eq 2 -and $parts[0].Trim().ToUpper() -eq "STRATA" -and $parts[1].Trim()) {
                $sd = $parts[1].Trim()
            }
        }
    }
    return (Split-Path $sd -Leaf)
}

function Get-BestStale([string]$Fam, [string]$BuildTag) {
    $bp = Join-Path $OutDir ("grid16-best-{0}-strata.json" -f $Fam)
    if (-not (Test-Path -LiteralPath $bp)) { return $true }
    $root = Split-Path $logDir -Parent
    # Wildcard в каталоге плюс -Filter на PS 5.1 даёт 0 файлов (зонд E:\tmp\probe_days_glob_2026-11-17.ps1:
    # form1 = 0, form2 = 2), поэтому маска идёт в полный путь, а не в -Filter.
    $days = @(Get-ChildItem -Path (Join-Path $root "*_session\grid16-2026-11-1*.jsonl") `
              -File -ErrorAction SilentlyContinue)
    foreach ($f in $days) {
        foreach ($line in @(Get-Content -LiteralPath $f.FullName -Encoding utf8)) {
            if (-not $line.Trim()) { continue }
            try { $r = $line | ConvertFrom-Json } catch { continue }
            if ($r.family -eq $Fam -and $r.leg -eq "strata" -and $r.tag -eq "tune" -and `
                $r.window -eq "160k" -and $r.rc -eq 0 -and $r.build -eq $BuildTag) { return $false }
        }
    }
    return $true
}

if ($Check) {
    Log ""
    Log "=== ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    if (-not (Test-Path -LiteralPath $Carrier)) { Log "  нет носителя: $Carrier"; $bad++ }
    if (-not (Test-Path -LiteralPath $OutDir)) { Log "  нет каталога профилей: $OutDir"; $bad++ }
    $tag = Get-StrataBuildTag
    Log ("  сборка носителя путей: {0}" -f $tag)
    $days = @(Get-ChildItem -Path (Join-Path (Split-Path $logDir -Parent) "*_session\grid16-2026-11-1*.jsonl") `
              -File -ErrorAction SilentlyContinue)
    Log ("  журналов съёмочных дней для признака свежести: {0}" -f $days.Count)
    foreach ($fam in $Fams) {
        $base = Join-Path $OutDir "grid16-$fam-160k.json"
        $baseL = Join-Path $OutDir "grid16-$fam-160k-L160k.json"
        $mw = Join-Path $OutDir "grid16-$fam-maxwin.json"
        Log ("  {0,-13} база 160k: {1,-7} профиль лесенки уже есть: {2}" -f `
             $fam, $(if ((Test-Path $base) -or (Test-Path $baseL)) { "есть" } else { "НЕТ" }), (Test-Path $mw))
        if (-not ((Test-Path $base) -or (Test-Path $baseL))) { $bad++ }
        Log ("  {0,-13} подбор: {1} (best-файл: {2})" -f $fam, `
             $(if (Get-BestStale $fam $tag) { "ПЕРЕСНЯТЬ" } else { "свежий" }), `
             (Test-Path -LiteralPath (Join-Path $OutDir ("grid16-best-{0}-strata.json" -f $fam))))
    }
    $last = 163840 + ([int]$Step * [int]$Limit)
    Log ("  ступени: шаг {0} x не более {1} -> верх серии {2} (сверка с 224k рамки: {3})" -f `
         $Step, $Limit, $last, $(if ($last -ge 223000) { "покрывает" } else { "НЕ покрывает" }))
    if ($last -lt 223000) { $bad++ }
    $busy = Get-StandBusy
    Log ("  зонд занятости: {0}" -f $(if ($busy.Count -eq 0) { "стенд свободен" } else { "стенд занят, строк $($busy.Count)" }))
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log "=== Очередь 9: лесенка четырёх семейств, старт $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) ==="

$tag = Get-StrataBuildTag
Log ("  сборка носителя путей: {0}" -f $tag)
# Долг подбора пересчитывается ПОСЛЕ ожидания стенда, а не на старте: очередь 12 снимает
# подбор семейств без best-файла (kat-q5km, heretic-q5km) раньше, чем эта очередь проснётся.
# Список, снятый на старте, устаревает за часы ожидания и дал бы второй съём тех же точек.
if (Wait-Stand "подбор на текущем движке") {
    $stale = @($Fams | Where-Object { Get-BestStale $_ $tag })
    if ($stale.Count -gt 0) {
        Log ("  подбор на текущем движке нужен: {0}" -f ($stale -join ','))
        Invoke-Stage -Name ("подбор на текущем движке: {0}" -f ($stale -join ',')) `
                     -LogName "queue9-tune-refresh.log" `
                     -Tail @("--run", ($stale -join ","), "--tune", "--legs", "strata", "--tag", "tune")
    } else { Log "  подбор свежий у всех семейств состава - пересъём не нужен" }
}

# База лесёнки - рамочная мера 160k ТЕКУЩЕЙ сборки: run_ladder берёт пороги ступени из
# frame_baseline и без неё не идёт вовсе. Отказ гейта на этой клетке (huihui-q5km 17.11
# 10:32:16 «nvidia-smi не ответил») обнуляет базу, а добор очереди 13 стоит ПОСЛЕ лесёнок.
# Принимать вместо неё меру 16.11 без штампа нельзя: она могла быть снята на sync1622.
# Клетка доснимается здесь; --skip-covered сам решает, кому нужен съём (закрытые не трогает).
if (Wait-Stand "рамка базы 160k") {
    Invoke-Stage -Name "рамка базы 160k перед лесёнками" -LogName "queue9-frame-basis.log" `
                 -Tail @("--run", ($Fams -join ","), "--windows", "160k", "--legs", "strata",
                         "--reps", "1", "--tag", "repeat", "--skip-covered", "--keep-going")
}

foreach ($fam in $Fams) {
    $mwPath = Join-Path $OutDir "grid16-$fam-maxwin.json"
    if (-not $Force -and (Test-Path -LiteralPath $mwPath)) {
        Log "  ${fam}: новый максимум уже зафиксирован профилем - лесенку не повторяем"
        continue
    }
    if (-not (Wait-Stand "лесенка $fam")) { break }
    $rc = Invoke-Stage -Name "лесенка $fam вверх от 160k" -LogName "queue9-ladder-$fam.log" -Tail @(
        "--run", $fam, "--ladder", "--reps", "3", "--ladder-step", $Step, "--ladder-limit", $Limit,
        "--tag", "ladder", "--keep-going")
    if ($rc -ne 0) { Log "  Лесенка $fam не закрыта - максимум остаётся прежним (профиль maxwin не перезаписан)" }
}

Log ""
Log "=== Сводка очереди 9 ==="
foreach ($r in $results) { Log ("  {0,-38} rc={1,-4} {2} мин" -f $r.Stage, $r.Rc, $r.Minutes) }
Log ("всего {0} стадий, часов {1:N2}" -f $results.Count, $stopwatch.Elapsed.TotalHours)
if (@($results | Where-Object { $_.Rc -ne 0 -and $_.Rc -ne 'dry' }).Count -gt 0) { exit 1 }
exit 0
