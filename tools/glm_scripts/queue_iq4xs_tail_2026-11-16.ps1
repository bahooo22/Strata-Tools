<#
    Хвост очереди 2 после перестановки приоритета (14:44, указание пользователя освободить
    Q4_K_M): подбор и лесенка kat-iq4xs плюс свод по артефакту.

    Стадии взяты дословно из queue_step3plus_2026-11-16.ps1 (строки 92-101) - их планировщик
    остановлен ДО запуска, поэтому меры не потеряны и не дублируются. Очередь 10
    (queue_ladder_q4km_now_2026-11-16.ps1) идёт впереди: она пишет сигнал
    E:\tmp\grid16\heretic-q4km-ladder-done.signal, и только после него плюс свободы стенда
    стартует kat-iq4xs. Иначе обе лесенки начали бы грузить две модели 19-21 ГиБ одновременно
    при 0,4 ГиБ свободной RAM - вытеснение страниц превратило бы pp в холодные числа.

    Вызов боевой:  powershell -File queue_iq4xs_tail_2026-11-16.ps1
    Проверка без стенда: ... -Check
#>
param(
    [switch]$Check,
    [switch]$DryRun,
    [string]$Fam = "kat-iq4xs",
    [int]$Reps = 3,
    [int]$StepTok = 10240,
    [int]$Limit = 6,
    [int]$WaitHours = 36
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"
$logDir = Join-Path $glm "2026-11-16_session"
$qLog = Join-Path $logDir "queue11-iq4xs-tail.log"
$py = "C:\Program Files\Python314\python.exe"
$carrier = Join-Path $glm "scripts\grid16_run_2026-11-16.py"
$outDir = "E:\tmp\grid16"
$gateSignal = Join-Path $outDir "heretic-q4km-ladder-done.signal"
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Log([string]$Message) {
    Add-Content -LiteralPath $qLog -Encoding utf8 -Value $Message
    Write-Host $Message
}

# Строки отдаются конвейером напрямую: `return , @()` на пустом результате распадается в
# $null, `@($null).Count` даёт 1, и окно никогда бы не открылось.
function Get-BusyRows {
    # Пустой список неотличим от провалившегося CIM-запроса, а здесь «пусто» открывает окно.
    # Мера - общее число процессов: на этой машине их всегда сотни, значит меньше двух десятков
    # бывает только при отказе запроса; тогда стенд считаем ЗАНЯТЫМ и окно не открываем.
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    if ($all.Count -lt 20) {
        Log "  ЗОНД НЕ СОСТОЯЛСЯ: список процессов пуст - окно НЕ открываем"
        return "  ЗОНД НЕ СОСТОЯЛСЯ"
    }
    # Переменная называется $marks, а не $pats: гейт glm/scripts/queue_marks_gate_2026-11-16.py
    # разбирает именно $marks, и пока список назывался иначе, связи «11 ждёт 2» в графе не было
    # - очередь 11 открывала окно по свободным python-носителям и могла выиграть старт у
    # планировщика подбора heretic-q4km (очередь 2), то есть два носителя в один порт.
    $marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "needle_160k_256k.py",
              "code_exec_2026-11-16.py", "code_probe.py", "strata-q36.exe", "llama-server",
              "queue_step3plus_2026-11-16.ps1")
    @($all | Where-Object {
        $cl = [string]$_.CommandLine
        $hit = $false
        foreach ($p in $marks) { if ($cl -like "*$p*") { $hit = $true } }
        $hit
      } | ForEach-Object { "  {0} {1}  {2}" -f $_.ProcessId, $_.Name, $_.CommandLine.Substring(0, [Math]::Min(150, $_.CommandLine.Length)) })
}

function Wait-Window {
    $deadline = (Get-Date).AddHours($WaitHours)
    while ($true) {
        $sig = Test-Path -LiteralPath $gateSignal
        $busy = Get-BusyRows
        if ($sig -and @($busy).Count -eq 0) { return $true }
        if ((Get-Date) -gt $deadline) { return $false }
        Log ("  жду окно: сигнал q4km {0}, занятых носителей {1}" -f $(if ($sig) { "есть" } else { "нет" }), @($busy).Count)
        Start-Sleep -Seconds 180
    }
}

function Invoke-Stage([string]$Name, [string]$LogName, [string[]]$Tail) {
    $stageLog = Join-Path $logDir $LogName
    if ($DryRun) { Log ("  DRY {0}: {1}" -f $Name, ($Tail -join ' ')); return 0 }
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

if ($Check) {
    Log ""
    Log "=== Очередь 11 (хвост очереди 2): ПРОВЕРКА СОСТАВА (стенд не трогаем) ==="
    $bad = 0
    foreach ($f in @($carrier, $py)) { if (-not (Test-Path -LiteralPath $f)) { Log "  нет файла: $f"; $bad++ } }
    $base = Join-Path $outDir "grid16-$Fam-160k.json"
    if (-not (Test-Path -LiteralPath $base)) { Log "  нет базового профиля: $base"; $bad++ }
    Log ("  сигнал-гейт: {0}" -f $(if (Test-Path -LiteralPath $gateSignal) { "уже есть (очередь 10 завершена)" } else { "ждём" }))
    $busy = Get-BusyRows
    Log ("  занятых носителей сейчас: {0}" -f @($busy).Count)
    Log "  стадии: подбор $Fam 160k -> лесенка $Fam вверх -> свод по артефакту"
    Log ("ПРОВЕРКА {0}: расхождений {1}" -f $(if ($bad -eq 0) { "ЗЕЛЁНАЯ" } else { "КРАСНАЯ" }), $bad)
    exit $(if ($bad -eq 0) { 0 } else { 1 })
}

Log ""
Log "=== Очередь 11: хвост очереди 2 ($Fam), старт $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) ==="
if (-not (Wait-Window)) {
    Log "  окно не открылось за $WaitHours ч - стадии НЕ сняты (это НЕ мера)"
    exit 2
}

# Подбор kat-iq4xs уже идёт в момент перестановки (планировщик очереди 2 успел начать его
# до остановки), поэтому стадия пропускается, если best-оси на диске: переснимать их -
# нарушить «не перемерять клетки, уже закрытые rc=0».
$bestFam = Join-Path $outDir "grid16-best-$Fam-strata.json"
$rcTune = "пропущен (мера есть)"
if (Test-Path -LiteralPath $bestFam) {
    Log "  подбор $Fam уже снят - стадию не повторяем, лесенка поедет по осям из best-профиля"
} else {
    $rcTune = Invoke-Stage -Name "подбор strata $Fam 160k" -LogName "queue11-tune-iq4xs.log" -Tail @(
        "--run", $Fam, "--tune", "--legs", "strata", "--windows", "160k", "--tag", "tune",
        "--keep-going", "--max-minutes", "40")
}

$rcLadder = "нет стадии"
if (Wait-Window) {
    $rcLadder = Invoke-Stage -Name "лесенка $Fam вверх от 160k" -LogName "queue11-ladder-iq4xs.log" -Tail @(
        "--run", $Fam, "--ladder", "--reps", "$Reps", "--ladder-step", "$StepTok",
        "--ladder-limit", "$Limit", "--tag", "ladder", "--keep-going")
} else {
    Log "  окно для лесенки не открылось - лесенка НЕ снята (это НЕ мера)"
}

if (-not (Wait-Window)) {
    Log "  окно для свода не открылось - свод НЕ снят"
    $rcReport = 2
} else {
    $rcReport = Invoke-Stage -Name "свод сетки" -LogName "queue11-report.log" -Tail @("--report")
}

Log ""
Log ("=== Очередь 11 итог: подбор rc={0}, лесенка rc={1}, свод rc={2}, часов {3:N2} ===" -f `
     $rcTune, $rcLadder, $rcReport, $sw.Elapsed.TotalHours)
exit 0
