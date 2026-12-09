<#
    Очередь 12, 17.11 02:2x: СЕТКА НА ОБНОВЛЁННОМ ДВИЖКЕ (sync1636) плюс долги шагов 3 и 4.

    Почему отдельная очередь, а не «поднять прежние». Замер 02:10-02:16 (engine_night_probe,
    grid_build_coverage, engine_freshness_probe):
      - носитель путей `E:\tmp\grid16\build-dir.txt` переключён на sync1636 в 22:12:50, то есть ЕЩЁ
        до паузы на «обновление»; результат сборки 22:19-23:01 в F:\tmp НЕ появился (ни одного файла
        с временем в окне), а чужие прогоны вечера `live1640-heretic-4k/96k.log` (22:42, 22:52)
        смотрят в тот же `F:\tmp\sync1636-build-strata\strata-q36.exe`;
      - след движка в журнале: 110 записей вообще без поля `build` (поле носитель пишет с редакции
        16.11), 13 чистых мер strata на sync1636 и 2 на sync1636-llama - все на окне 160k;
      - значит клетки 64k-128k обеих ног и большая часть 160k сняты на ПРЕЖНЕМ движке (sync1622) и
        в свод «на обновлённом движке» не годятся: пересъём обязателен, а не опционален.

    Порядок: рамка strata (пять семейств), рамка llama, затем долги подбора (шаг 3: нет best-файла
    у heretic-q5km, kat-q5km, heretic-q4km; best heretic-q4km датирован 14:46 - из грязного окна) и
    лесёнка heretic-q4km (шаг 4: maxwin-профилей нет ни у одного семейства, очередь 10 мертва).
    Иглы и код (шаг 5) делают живые очереди 5 и 8 - сюда их не ставлю, чтобы не снять клетку дважды.
    Лесёнки четырёх семейств - живая очередь 9.

    Сериализация: гейт смотрит на python-носители, движки и серверы (имена меток), а НЕ на спящие
    планировщики очередей 5/8/9: они ждут на собственных гейтах и могут не выйти никогда, поэтому
    «ждать полного дренажа планировщиков» означало бы рамку, не начатую никогда. Тяжесть двух
    загрузок отсекает сам носитель: RAM-гейт 18/22/24 ГиБ (замер 02:10: свободно 7,3 ГиБ) и гейт
    занятости VRAM. Для тех, кто хочет именно полный дренаж, есть -WithPlanners - имена собираются
    глобом каталога, а не списком (ручной список уже ослеплял мерку на две очереди). Своё имя из
    меток исключено намеренно.

    Вечера опаснее: мой сторож wait_build_then_capture (pid 556) висит на незакрытом конвейере и
    оживёт, как только умрут поднятые им очереди - тогда он поднимет очереди 2 и 10, а у них те же
    клетки рамки. Столкновение сделано безобидным флагом --skip-covered: носитель считает чистые
    мерки ТОЛЬКО текущей сборки (selftest skip_covered_counts_current_build), поэтому клетка,
    закрытая на sync1636 любой очередью, второй раз не снимается, а снятая на sync1622 - переснимается.

    Вызов:  powershell -File queue_eng1636_frame_2026-11-17.ps1
    Без стенда: ... -Check     Расписание без прогона: ... -DryRun
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [switch]$NoDrain,
    [switch]$WithPlanners,
    [int]$WaitHours = 20,
    [int]$ProbeSec = 120,
    [string]$Python = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe",
    [string]$Carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py",
    [string]$OutDir = "E:\tmp\grid16",
    [string]$Tag = "repeat",
    [string]$WindowsCsv = "64k,80k,96k,128k,160k",
    [string]$FamsCsv = "heretic-q4km,heretic-q5km,huihui-q5km,kat-q5km,kat-iq4xs"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$scripts = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session"
$queueLog = Join-Path $logDir "queue12-eng1636-frame.log"
$results = [System.Collections.Generic.List[object]]::new()
$sw = [System.Diagnostics.Stopwatch]::StartNew()

$Fams = @($FamsCsv -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$Wins = @($WindowsCsv -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$OwnLeaf = Split-Path $MyInvocation.MyCommand.Path -Leaf

if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }

function Log([string]$Message) {
    Add-Content -LiteralPath $queueLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

. (Join-Path $scripts "stand_probe_2026-11-16.ps1")

function Get-QueueMarks {
    # Метки планировщиков - из каталога, кроме собственного имени: собственный файл в метках дал бы
    # вечное «занято» (тот же класс дефекта, что инлайновый CIM-зонд на дочернем powershell).
    $leaf = $OwnLeaf
    $names = @(Get-ChildItem -LiteralPath $scripts -Filter "queue_*.ps1" |
               Where-Object { $_.Name -ne $leaf } | ForEach-Object { $_.Name })
    $names += @("relaunch_sleepers_2026-11-16.ps1", "wait_build_then_capture_2026-11-16.ps1",
                "wait_captures_drain_2026-11-17.ps1", "stop_stuck_guard_2026-11-17.ps1")
    return $names
}

# Ядро меток - носители и движки: они держат GPU и RAM, поэтому в одну точку с ними нельзя.
# Имена планировщиков добавляются только по -WithPlanners: спящие очереди 5/8/9 могут не выйти
# никогда, и «ждать полного дренажа» означало бы рамку, не начатую никогда.
$BUSY_MARKS = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "needle_160k",
                "code_exec_2026-11-16.py", "coder_grid_2026-11-16.py", "llama-server",
                "strata-q36.exe", "serve.server",
                # Компиляторщики: без них очередь стартовала под сборкой (зонд видел только
                # носители и движки), а носитель гейт на сборку получил лишь 17.11.
                "nvcc.exe", "cicc.exe", "ptxas.exe", "cl.exe", "cmake.exe", "ninja.exe")
if ($WithPlanners) { $BUSY_MARKS += (Get-QueueMarks) }

function Get-StandBusy {
    $rows = Get-StandBusyRows -Marks $BUSY_MARKS
    if ($null -eq $rows) {
        return , @("  ЗОНД НЕ СОСТОЯЛСЯ :: инлайновый CIM-запрос не вернул список процессов")
    }
    $out = @($rows | ForEach-Object {
        $p = $_ -split '\|', 4
        $tail = $p[3]; if ($tail.Length -gt 130) { $tail = $tail.Substring(0, 130) }
        "  {0} {1} {2}  {3}" -f $p[0], $p[1], $p[2], $tail
    })
    if ($out.Count -gt 8) { $out = $out[0..7] + @("  ... всего $($out.Count)") }
    return , $out
}

function Wait-Drain([string]$Why) {
    if ($NoDrain) { Log "  гейт дренажа пропущен (-NoDrain)"; return $true }
    $busy = Get-StandBusy
    $dl = [DateTime]::Now.AddHours($WaitHours)
    $beat = 0
    while ($busy.Count -gt 0) {
        if ([DateTime]::Now -gt $dl) {
            Log "  ожидание дренажа дольше $WaitHours ч - $Why не снят (это НЕ мера)"; return $false
        }
        # Heartbeat обязателен: без строки в журнале мёртвый планировщик неотличим от спящего,
        # а первый экземпляр очереди 12 умер именно молча (последняя строка - шапка, .err пустой).
        if ($beat -eq 0 -or ($beat * $ProbeSec) % 600 -eq 0) {
            Log ("      дренаж: занято строк {0}, жду {1} с (проба {2}, потолок {3} ч) - {4}" -f
                 $busy.Count, $ProbeSec, $beat, $WaitHours, $Why)
        }
        $beat++
        Start-Sleep -Seconds $ProbeSec
        $busy = Get-StandBusy
    }
    return $true
}

function Invoke-Stage([string]$Name, [string]$LogName, [string[]]$Tail) {
    $stageLog = Join-Path $logDir $LogName
    if ($DryRun) {
        Log ("  DRY {0}  ::  {1}" -f $Name, ($Tail -join ' '))
        $results.Add([pscustomobject]@{Stage=$Name;Rc='dry';Minutes=0}); return
    }
    if (-not (Wait-Drain $Name)) {
        $results.Add([pscustomobject]@{Stage=$Name;Rc='wait-timeout';Minutes=0})
        Log "  стадия НЕ начата: стенд не дренажировался"; return
    }
    Log ("[{0}] СТАДИЯ: {1}" -f $sw.Elapsed.ToString('hh\:mm\:ss'), $Name)
    $t0 = Get-Date
    & $Python -X utf8 $Carrier @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $lines = @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue)
    $min = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    $results.Add([pscustomobject]@{Stage=$Name;Rc=$rc;Minutes=$min})
    Log ("      rc={0} за {1} мин, лог: {2} ({3} строк)" -f $rc, $min, $stageLog, $lines.Count)
    if ($rc -ne 0) {
        foreach ($line in @($lines | Select-Object -Last 25)) {
            if ($line.ToString().Trim()) { Log "        | $line" }
        }
    }
}

if ($Check) {
    Log ""
    Log "=== ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    if (-not (Test-Path -LiteralPath $Carrier)) { Log "  нет носителя: $Carrier"; $bad++ }
    if (-not (Test-Path -LiteralPath $Python)) { Log "  нет python: $Python"; $bad++ }
    $bdf = Join-Path $OutDir "build-dir.txt"
    if (Test-Path -LiteralPath $bdf) {
        foreach ($l in @(Get-Content -LiteralPath $bdf -Encoding utf8)) {
            if ($l.Trim()) { Log ("  носитель путей: {0}" -f $l.Trim()) }
        }
    } else { Log "  build-dir.txt НЕТ - носитель возьмёт прежний sync1622"; $bad++ }
    # Пути движков - из носителя build-dir.txt, а не из константы sync1636: после переключения
    # сборки константа печатала бы «ЕСТЬ» для дерева, на котором носитель уже не снимает.
    $bp = @{}
    if (Test-Path -LiteralPath $bdf) {
        foreach ($l in @(Get-Content -LiteralPath $bdf -Encoding utf8)) {
            $parts = $l.Trim() -split '=', 2
            if ($parts.Count -eq 2 -and $parts[1].Trim()) { $bp[$parts[0].Trim().ToUpper()] = $parts[1].Trim() }
        }
    }
    $sd = if ($bp["STRATA"]) { $bp["STRATA"] } else { "F:\tmp\sync1622-build-strata" }
    $ld = if ($bp["LLAMA"]) { $bp["LLAMA"] } else { "F:\tmp\sync1622-build-llama\bin" }
    $sp = Join-Path $sd "strata-q36.exe"
    Log ("  движок strata: {0}  {1}" -f $(if (Test-Path -LiteralPath $sp) { "ЕСТЬ" } else { "НЕТ" }), $sp)
    if (-not (Test-Path -LiteralPath $sp)) { $bad++ }
    $lp = Join-Path $ld "llama-server.exe"
    Log ("  движок llama: {0}  {1}" -f $(if (Test-Path -LiteralPath $lp) { "ЕСТЬ" } else { "НЕТ" }), $lp)
    if (-not (Test-Path -LiteralPath $lp)) { $bad++ }
    # Метка рамки обязана быть из GRID_TAGS носителя ("", repeat, retry-tokfix, retry-llama):
    # с меткой eng1636 записи не попадали в медиану рамки и --skip-covered их не видел.
    Log ("  рамка: {0} x {1} = {2} клеток на семейство-ногу, метка {3}" -f $Fams.Count, $Wins.Count, ($Fams.Count * $Wins.Count), $Tag)
    Log ("  меток планировщиков (-WithPlanners): {0} (своё имя {1} исключено)" -f (Get-QueueMarks).Count, $OwnLeaf)
    $busy = Get-StandBusy
    Log ("  зонд занятости: {0}" -f $(if ($busy.Count -eq 0) { "стенд дренажирован" } else { "занято строк $($busy.Count)" }))
    foreach ($b in $busy) { Log $b }
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log ("=== Очередь 12: рамка на движке {0}, старт {1} ===" -f $Tag, (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))

# Шаг 2 на новом движке: рамка сначала strata-ногой, потом llama - свод получает одну ногу целиком.
foreach ($leg in @("strata", "llama")) {
    foreach ($fam in $Fams) {
        Invoke-Stage -Name ("рамка {0} {1} x{2}" -f $fam, $leg, ($Wins -join '/')) `
                     -LogName ("queue12-frame-{0}-{1}.log" -f $fam, $leg) `
                     -Tail @("--run", $fam, "--windows", ($Wins -join ","), "--legs", $leg,
                             "--reps", "1", "--tag", $Tag, "--skip-covered", "--keep-going")
    }
}

# Долг шага 3: подбор strata там, где best-файла нет вовсе или он из грязного окна (14:46 q4km).
$tuneStrata = @($Fams | Where-Object {
    $p = Join-Path $OutDir ("grid16-best-{0}-strata.json" -f $_)
    (-not (Test-Path -LiteralPath $p)) -or $_ -eq "heretic-q4km"
})
if ($tuneStrata.Count -gt 0) {
    Invoke-Stage -Name ("подбор strata: {0}" -f ($tuneStrata -join ',')) `
                 -LogName "queue12-tune-strata-debt.log" `
                 -Tail @("--run", ($tuneStrata -join ","), "--tune", "--legs", "strata", "--tag", "tune")
}
# Долг шага 3 llama-ногой: семейства без best-файла llama.
$tuneLlama = @($Fams | Where-Object { -not (Test-Path -LiteralPath (Join-Path $OutDir ("grid16-best-{0}-llama.json" -f $_))) })
if ($tuneLlama.Count -gt 0) {
    Invoke-Stage -Name ("подбор llama: {0}" -f ($tuneLlama -join ',')) `
                 -LogName "queue12-tune-llama-debt.log" `
                 -Tail @("--run", ($tuneLlama -join ","), "--tune", "--legs", "llama", "--tag", "tune")
}

# Долг шага 4: лесёнка вверх семейства, у которого maxwin нет и чья приоритетная очередь мертва.
foreach ($fam in $Fams) {
    $mw = Join-Path $OutDir ("grid16-{0}-maxwin.json" -f $fam)
    if (Test-Path -LiteralPath $mw) { Log ("  лесёнка {0}: максимум уже зафиксирован - не повторяем" -f $fam); continue }
    if ($fam -ne "heretic-q4km") { Log ("  лесёнка {0}: её снимает живая очередь 9 - здесь не дублируем" -f $fam); continue }
    Invoke-Stage -Name "лесёнка heretic-q4km вверх от 160k" -LogName "queue12-ladder-q4km.log" `
                 -Tail @("--run", $fam, "--ladder", "--reps", "3", "--ladder-step", "10240",
                         "--ladder-limit", "6", "--tag", "ladder", "--keep-going")
}

Log ""
Log "=== Сводка очереди 12 ==="
foreach ($r in $results) { Log ("  {0,-46} rc={1,-12} {2} мин" -f $r.Stage, $r.Rc, $r.Minutes) }
Log ("всего {0} стадий, часов {1:N2}" -f $results.Count, $sw.Elapsed.TotalHours)
Log "  свод по движку: python -X utf8 grid_build_coverage_2026-11-17.py (поле build в JSONL)"
if (@($results | Where-Object { $_.Rc -ne 0 -and $_.Rc -ne 'dry' }).Count -gt 0) { exit 1 }
exit 0
