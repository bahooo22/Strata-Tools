<#
    Очередь 10 вечера 16.11 - ЛЕСЕНКА heretic-q4km ВПЕРЁД ОЧЕРЕДИ.

    Причина (указание пользователя 14:41: «сделай сейчас, чтобы я мог передислоцировать
    модели»): в очереди 9 (queue_ladder_rest_2026-11-16.ps1) heretic-q4km стоит последней
    из четырёх семейств, а перед ней - подбор и лесенка kat-iq4xs в очереди 2. По замеренным
    точкам (160k: горячая точка 280 с, загрузка модели 2-4 мин) это ~6 ч GPU до начала
    q4km-лесенки и ещё ~2-3 ч самой серии - модель Q4_K_M оставалась бы занятой до утра.

    Что делает прогон:
      0) запоминает время best-файла и, пока планировщик очереди 2 жив, ждёт ПОЯВЛЕНИЯ живого
         подбора heretic-q4km (-TuneStartWaitHours, по умолчанию 12): очередь 2 в режиме
         -OnlyTune стартует только после освобождения стенда очередью 4, а лесёнка, начатая
         раньше, поехала бы по осям 14:46 - мерка apply_best сама отказалась их переносить;
      1) снимает с очереди 2 её СЛЕДУЮЩИЕ стадии -
         родитель-планировщик останавливается, живой python подбора q4km не трогается
         (Stop-Process на Windows детей не убивает), снятые меры append-only не теряются;
      2) ждёт конца подбора: именно он пишет grid16-best-<fam>-strata.json, из которого
         run_ladder берёт оси (grid16_run_2026-11-16.py:957); без файла лесенка поехала бы
         на осях таблицы и колонка «новое окно» измерялась бы не на лучшем наборе. Если подбор
         заявлялся, но best-файл не помолодел - выход rc=2, а не молчаливая съёмка на старом;
      3) ждёт свободы стенда (python-носитель/движок), затем снимает лесенку: шаг 10240,
         не больше 6 ступеней над 160k (верх серии 223840 = измеренный 11.11 потолок 224k),
         --reps 2 (медиана из двух, как требует критерий «повторы обозначены x2»; очередь 9
         использует 3 повтора, здесь экономия ~40 мин GPU ради освобождения модели);
      4) иглы правильности на зафиксированном новом максимуме (профиль ступени
         grid16-<fam>-<win>-L<win>.json - его разбирает CFG_RE сводчика, maxwin-профиль нет);
      5) пишет вердикт и время, после которого модель свободна.

    Вызов боевой:  powershell -File queue_ladder_q4km_now_2026-11-16.ps1
    Проверка без стенда: ... -Check
    Без съёмки: ... -DryRun
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [string]$Fam = "heretic-q4km",
    [int]$Reps = 2,
    [int]$StepTok = 10240,
    [int]$Limit = 6,
    [int]$LadderPort = 8196,
    [int]$NeedlePort = 8197,
    [int]$TuneWaitMin = 90,
    [int]$StandWaitMin = 300,
    [int]$TuneStartWaitHours = 12,
    [switch]$SkipNeedles,
    [string]$Queue2Script = "queue_step3plus_2026-11-16.ps1"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"
$logDir = Join-Path $glm "2026-11-16_session"
$qLog = Join-Path $logDir "queue10-ladder-q4km.log"
$py = "C:\Program Files\Python314\python.exe"
$carrier = Join-Path $glm "scripts\grid16_run_2026-11-16.py"
$needleScript = Join-Path $glm "scripts\needle_run.py"
$outDir = "E:\tmp\grid16"
$bestFile = Join-Path $outDir "grid16-best-$Fam-strata.json"
$freeSignal = Join-Path $outDir "$Fam-ladder-done.signal"
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Log([string]$Message) {
    Add-Content -LiteralPath $qLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

# Зонд занятости: python-носители и движки. Наш процесс - powershell.exe, в выборку не
# попадает, поэтому дефект A (дочерний powershell совпадает со своими метками) здесь не возникает.
# Строки отдаются конвейером НАПРЯМУЮ (без `return , @()`): пустой массив через запятую
# распадается в $null, а `@($null).Count` - это 1, и стенд вечно считался бы занятым.
# Различение причин отказа: пустой отфильтрованный список неотличим от провалившегося
# CIM-запроса (при 0,3 ГиБ свободной RAM запрос откусывает молча), а «пусто» здесь означает
# «стенд свободен, стартуем». Поэтому сначала берём ВСЕ процессы - их на этой машине всегда
# сотни; если их меньше двух десятков, зонд не состоялся и стенд считается ЗАНЯТЫМ.
function Get-ProbeAll {
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    if ($all.Count -lt 20) { return $null }
    return $all
}

function Get-BusyRows([string[]]$Patterns) {
    $all = Get-ProbeAll
    if ($null -eq $all) {
        Log "  ЗОНД НЕ СОСТОЯЛСЯ: список процессов пуст - стенд считаем занятым, стадию не поднимаем"
        return "  ЗОНД НЕ СОСТОЯЛСЯ"
    }
    @($all | Where-Object {
        $cl = [string]$_.CommandLine
        $hit = $false
        foreach ($p in $Patterns) { if ($cl -like "*$p*") { $hit = $true } }
        $hit
    } | ForEach-Object { "  {0} {1}  {2}" -f $_.ProcessId, $_.Name, $_.CommandLine.Substring(0, [Math]::Min(150, $_.CommandLine.Length)) })
}

function Get-Queue2Pids {
    @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessId -ne $PID -and [string]$_.CommandLine -like "*$Queue2Script*" })
}

function Show-State {
    $tuneReal = @(Get-BusyRows @("--run $Fam --tune"))
    $any = @(Get-BusyRows @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "strata-q36.exe", "llama-server"))
    $q2 = @(Get-Queue2Pids)
    Log ("  состояние: планировщик очереди 2 пидов {0}, носителей на стенде {1}, подбор {2} живёт {3}" -f `
         $q2.Count, $any.Count, $Fam, $tuneReal.Count)
    foreach ($r in $tuneReal) { Log ("    подбор:" + $r) }
    return @{Queue2 = $q2; Stand = $any; Tune = $tuneReal }
}

if ($Check) {
    Log ""
    Log "=== Очередь 10: ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    foreach ($f in @($carrier, $needleScript, $py)) {
        if (-not (Test-Path -LiteralPath $f)) { Log "  нет файла: $f"; $bad++ }
    }
    $base = Join-Path $outDir "grid16-$Fam-160k.json"
    if (-not (Test-Path -LiteralPath $base)) { Log "  нет базового профиля: $base"; $bad++ }
    $top = 163840 + ($StepTok * $Limit)
    Log ("  ступени: 160k + {0} x {1} -> верх серии {2} (покрывает 224k рамки: {3})" -f `
         $StepTok, $Limit, $top, $(if ($top -ge 223000) { "да" } else { "НЕТ" }))
    if ($top -lt 223000) { $bad++ }
    Log ("  повтор на ступени: {0} (снимков в серии {1}, медиана x{0} - критерий «повторы обозначены x2»)" -f `
         $Reps, (($Limit + 1) * $Reps))
    Log ("  best-оси: {0}" -f $(if (Test-Path -LiteralPath $bestFile) { "есть $bestFile" } else { "ещё нет - пишутся концом подбора" }))
    $st = Show-State
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log "=== Очередь 10: лесенка $Fam в приоритете, старт $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) ==="

# 0. Время best-файла ДО всего - по нему сверяем, что пересъём осей действительно случился.
$bestBefore = if (Test-Path -LiteralPath $bestFile) { (Get-Item -LiteralPath $bestFile).LastWriteTime } else { $null }
$tuneSeen = $false

# 0.5 Не снимать планировщик очереди 2, пока она пересъём осей ЕЩЁ НЕ НАЧАЛА: при живой
# очереди 2 и мёртвом подборе best-файл обязан старым (его пишет только конец подбора), а
# лесёнка на старых осях - ровно тот дефект порядка, из-за которого очередь 2 и была
# разбита на -OnlyTune. Ждём появления живого подбора этой модели.
if ($TuneStartWaitHours -gt 0 -and -not $DryRun) {
    $deadline0 = (Get-Date).AddHours($TuneStartWaitHours)
    while ($true) {
        $tuneNow = @(Get-BusyRows @("--run $Fam --tune"))
        $q2now = @(Get-Queue2Pids)
        if (@($tuneNow).Count -gt 0 -and $tuneNow[0] -notmatch "ЗОНД НЕ СОСТОЯЛСЯ") {
            Log "  подбор $Fam жив - переходим к обычному сценарию"; $tuneSeen = $true; break
        }
        if (@($q2now).Count -eq 0) { Log "  планировщика очереди 2 нет - пересъёма не будет, лесёнка на том, что есть"; break }
        if ((Get-Date) -gt $deadline0) {
            Log "  за $TuneStartWaitHours ч очередь 2 так и не начала подбор $Fam - лесёнку НЕ начинаю, чтобы не мерить по устаревшим осям"
            exit 2
        }
        Start-Sleep -Seconds 120
    }
}

# 1. Снять с очереди 2 её следующие стадии (подбор и лесенка kat-iq4xs). Живой python не трогаем.
$q2 = Get-Queue2Pids
if (@($q2).Count -eq 0) {
    Log "  планировщик очереди 2 не живёт - снимать нечего"
}
foreach ($p in @($q2)) {
    Log ("  останавливаю планировщик очереди 2: pid={0} созд. {1}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'))
    Log ("    командная строка: {0}" -f $p.CommandLine.Substring(0, [Math]::Min(160, $p.CommandLine.Length)))
    if (-not $DryRun) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction Continue
        Start-Sleep -Seconds 2
        $still = @(Get-Queue2Pids | Where-Object { $_.ProcessId -eq $p.ProcessId })
        Log ("    после остановки живой копии: {0}" -f @($still).Count)
    }
}

# 2. Дождаться конца подбора: best-файл = оси для лесенки и последняя мера шага 3 этой модели.
if (-not $DryRun) {
    $deadline = (Get-Date).AddMinutes($TuneWaitMin)
    $tick = 0
    while ($true) {
        $tune = Get-BusyRows @("--run $Fam --tune")
        if (@($tune).Count -eq 0) { break }
        if ((Get-Date) -gt $deadline) {
            Log "  ПОСЛЕ $TuneWaitMin мин подбор всё ещё жив - лесенку НЕ начинаю, стенд занят"
            exit 2
        }
        # Опрос 10 с, чтобы стартовать раньше спящих очередей 4-9 (их интервал 240 с):
        # кто первый поднимет python-носитель, тот и держит стенд меткой в командной строке.
        $tick++
        if (($tick % 12) -eq 1) { Log ("  жду конца подбора (живых носителей {0})" -f @($tune).Count) }
        Start-Sleep -Seconds 10
    }
    if (Test-Path -LiteralPath $bestFile) {
        $nowBest = (Get-Item -LiteralPath $bestFile).LastWriteTime
        Log ("  best-оси: {0} (время {1})" -f $bestFile, $nowBest.ToString('HH:mm:ss'))
        # Пересъём заявлялся - значит файл обязан ОМОЛОДИТЬся, иначе лесёнка мерилась бы по
        # осям, которые носитель уже отверг как грязные (мера apply_best: 14:46:59 внутри
        # окна компиляции). Молча продолжать в этом случае нельзя.
        if ($tuneSeen -and $null -ne $bestBefore -and $nowBest -le $bestBefore) {
            Log ("  best-файл НЕ обновился (было {0}) - лесёнку НЕ начинаю" -f $bestBefore.ToString('HH:mm:ss'))
            exit 2
        }
    } else {
        Log "  ВНИМАНИЕ: grid16-best-$Fam-strata.json не появился - лесенка пойдёт на осях таблицы"
    }
}

function Invoke-Carrier([string]$Name, [string]$LogName, [string[]]$Tail) {
    $stageLog = Join-Path $logDir $LogName
    if ($DryRun) { Log ("  DRY {0}: {1}" -f $Name, ($Tail -join ' ')); return 0 }
    # Перед каждой стадией - ожидание свободы стенда: очереди 4-9 спят с тем же условием,
    # и старт двухсъёмочных стадий одновременно дал бы вытеснение страниц и ложные pp.
    $deadline = (Get-Date).AddMinutes($StandWaitMin)
    $prevBusy = -1
    while ($true) {
        $busy = @(Get-BusyRows @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "needle_160k_256k.py", "code_exec_2026-11-16.py", "strata-q36.exe", "llama-server"))
        if ($busy.Count -eq 0) { break }
        if ((Get-Date) -gt $deadline) {
            Log ("  стенд занят дольше {0} мин - стадия {1} НЕ снята (это НЕ мера)" -f $StandWaitMin, $Name)
            foreach ($b in $busy[0..([Math]::Min(3, $busy.Count - 1))]) { Log ("  строка:" + $b) }
            return 2
        }
        if ($busy.Count -ne $prevBusy) {
            Log ("  жду свободы стенда перед «{0}» (занятых {1})" -f $Name, $busy.Count)
            $prevBusy = $busy.Count
        }
        # Опрос 20 с: спящие очереди 4-9 проверяют стен раз в 240 с, и на освобождении стенда
        # выигрывает тот, кто первый поднимет python-носитель (его метка и заносит стенд в занятой).
        Start-Sleep -Seconds 20
    }
    Log ("[{0}] СТАДИЯ: {1}" -f $sw.Elapsed.ToString('hh\:mm\:ss'), $Name)
    $t0 = Get-Date
    $python = if (Test-Path $py) { $py } else { "python" }
    & $python -X utf8 $carrier @Tail *> $stageLog
    $rc = $LASTEXITCODE
    $spent = [int](New-TimeSpan -Start $t0 -End (Get-Date)).TotalMinutes
    Log ("      rc={0} за {1} мин, лог: {2}" -f $rc, $spent, $stageLog)
    foreach ($line in @(Get-Content -LiteralPath $stageLog -Encoding utf8 -ErrorAction SilentlyContinue | Select-Object -Last 12)) {
        if ($line.ToString().Trim()) { Log ("        | {0}" -f $line) }
    }
    return $rc
}

# 3. Лесенка вверх от 160k по осям подбора.
$rcLadder = Invoke-Carrier -Name "лесенка $Fam вверх от 160k" -LogName "queue10-ladder-$Fam.log" -Tail @(
    "--run", $Fam, "--ladder", "--reps", "$Reps", "--ladder-step", "$StepTok",
    "--ladder-limit", "$Limit", "--tag", "ladder", "--keep-going")

# 4. Фиксация нового максимума и иглы правильности на нём (профиль ступени разбирает сводчик).
$newWin = ""
$mwp = Join-Path $outDir "grid16-$Fam-maxwin.json"
if (Test-Path -LiteralPath $mwp) {
    try { $newWin = [string]((Get-Content -LiteralPath $mwp -Raw -Encoding UTF8 | ConvertFrom-Json).max_window) } catch { $newWin = "" }
}
Log ("  новый максимум по профилю: {0}" -f $(if ($newWin) { $newWin } else { "не зафиксирован (прежний 160k)" }))
if ($SkipNeedles -or -not $newWin) {
    Log "  иглы на новом максимуме пропускаю"
} else {
    $cfg = Join-Path $outDir "grid16-$Fam-$newWin-L$newWin.json"
    if (-not (Test-Path -LiteralPath $cfg)) {
        Log "  нет профиля ступени $cfg - иглы на новом максимуме не сняты (это НЕ мера)"
    } elseif ($DryRun) {
        Log "  DRY иглы $Fam $newWin"
    } else {
        $ndLog = Join-Path $logDir "queue10-needle-$Fam-$newWin.log"
        $python = if (Test-Path $py) { $py } else { "python" }
        & $python -X utf8 $needleScript --cfg $cfg --port "$NeedlePort" `
            --positions "start,mid,end" --runs 2 --max-tokens 64 --load-budget 2400 `
            --out "E:\tmp\needle-$Fam-$newWin.jsonl" *> $ndLog
        Log ("  иглы на новом максимуме: rc={0}, лог {1}" -f $LASTEXITCODE, $ndLog)
        foreach ($line in @(Get-Content -LiteralPath $ndLog -Encoding utf8 -ErrorAction SilentlyContinue | Select-Object -Last 4)) {
            if ($line.ToString().Trim()) { Log ("    | {0}" -f $line) }
        }
    }
}

$doneAt = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
if (-not $DryRun) { Set-Content -LiteralPath $freeSignal -Encoding utf8 -Value "лесенка $Fam завершена $doneAt rc=$rcLadder максимум=$newWin" }
Log ""
Log ("=== Очередь 10 итог: лесенка rc={0}, новый максимум {1}, модель {2} свободна с {3} (часов шло {4:N2}) ===" -f `
     $rcLadder, $(if ($newWin) { $newWin } else { "160k (прежний)" }), $Fam, $doneAt, $sw.Elapsed.TotalHours)
exit $(if ($rcLadder -eq 0 -or $rcLadder -eq 2) { 0 } else { 1 })
