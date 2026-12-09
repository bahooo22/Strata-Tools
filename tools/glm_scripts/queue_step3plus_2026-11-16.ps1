# Очередь 2 (шаги 1-4 плана ocean-cave-trout): иглы Q4_K_M, подбор на 160k, лесенка kat-iq4xs.
# Стартует ТОЛЬКО когда стенд свободен: стенд один, конфликт портов 8130-8194 и RAM-гейта
# отравил бы меру обеих очередей. Ждёт, потом идёт строго последовательно.
#   powershell -File queue_step3plus_2026-11-16.ps1            # ждать и идти
#   powershell -File queue_step3plus_2026-11-16.ps1 -NoWait    # не ждать (стенд уже проверен)
#   powershell -File queue_step3plus_2026-11-16.ps1 -OnlyNeedles
#   powershell -File queue_step3plus_2026-11-16.ps1 -Check      # разбор + зонд, без GPU
#   powershell -File queue_step3plus_2026-11-16.ps1 -OnlyTune   # только пересъём осей Q4_K_M
# -OnlyTune заведён ради порядка плана: иглы и лесёнка обязаны идти ПОСЛЕ отобранных осей,
# а в этой очереди иглы стоят первой стадией. Подбор и лесёнка kat-iq4xs при этом не теряются
# - их снимает очередь 11 (queue_iq4xs_tail_2026-11-16.ps1), подбор трёх остальных семейств
# очередь 7 (queue_tune_strata_rest_2026-11-16.ps1).
# Логи стад - glm/2026-11-16_session/queue2-*.log.
param([switch]$NoWait, [switch]$OnlyNeedles, [switch]$Check, [int]$WaitLimitHours = 12,
      [switch]$OnlyTune)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Continue"
$py = "C:\Program Files\Python314\python.exe"
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"
$carrier = "$glm\scripts\grid16_run_2026-11-16.py"
$needle = "$glm\scripts\needle_run.py"
$logDir = Get-ChildItem "E:\eXample\Documents\Source\Github\_work_with_llm\glm" -Directory |
          Where-Object { $_.Name -like "*_session" } | Sort-Object Name | Select-Object -Last 1
if (-not $logDir) { Write-Output "Очередь 2 НЕ СТАРТОВАЛА: нет каталога *_session в хранилище"; exit 2 }
$logDir = $logDir.FullName
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

# Общий инлайновый зонд (дочерний powershell засчитывал бы сам себя - см. stand_probe).
. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
# В метках стоят ТОЛЬКО предшественники этой очереди (1, 3, 4) - те, чей прогон обязан
# закончиться до пересъёма осей. Очереди, идущие ПОСЛЕ меня (7, 10, 11, иглы, код), сюда не
# пишутся: они и так ждут свободный стенд, а их имена в этом списке дали бы взаимную
# блокировку - две спящие очереди навечно блокируют друг друга.
$marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "llama-server",
           "strata-q36.exe", "code_exec_2026-11-16.py", "serve.server",
           "queue_step1_step2_2026-11-16.ps1", "queue_llama_backfill_2026-11-16.ps1")

function stand_busy {
    # Занято, если живёт носитель, любая нога, сервер движка ИЛИ powershell-процесс очереди,
    # которая обязана идти впереди этой. Без чужих имён две спящие очереди просыпаются в одну
    # минуту между стадиями друг друга и встают в один порт. Своё имя не упоминаем: вторая
    # копия этого же скрипта молча заблокировала бы первую. Метки - из фактических командных
    # строк (мера 16.11: процесс называется strata-q36.exe, а не strata.exe).
    $n = Get-StandBusyCount -Marks $marks
    if ($n -lt 0) { return "зонд занятости не состоялся" }
    if ($n -eq 0) { return $null }
    return "процессов на стенде: $n"
}

# Разбор скрипта как гейт: PowerShell читает файл целиком до исполнения, поэтому -Check
# ловит синтаксическую ошибку, не трогая занятый стенд. Зонд здесь же - иначе `-Check`
# печтал бы «ок», ничего не сказав о том, на что очередь наткнётся при пробуждении.
if ($Check) {
    Write-Output "разбор очереди 2 ок, меток занятости $($marks.Count)"
    $busy = stand_busy
    Write-Output ("зонд: " + $(if ($null -eq $busy) { "стенд свободен" } else { "занято - $busy" }))
    exit 0
}

if (-not $NoWait) {
    $deadline = (Get-Date).AddHours($WaitLimitHours)
    while ($true) {
        $busy = stand_busy
        if (-not $busy) { break }
        if ((Get-Date) -gt $deadline) {
            Write-Output "Очередь 2 НЕ СТАРТОВАЛА: стенд занят ($busy) дольше $WaitLimitHours ч"
            exit 2
        }
        Start-Sleep -Seconds 60
    }
    Write-Output "стенд свободен, очередь 2 идёт"
}

$results = @()
$script:lastRc = 0
function Run-Stage {
    param([string]$Name, [string[]]$Cmd, [string]$Log)
    Write-Output "=== $Name ==="
    & $py @Cmd *> $Log
    $rc = $LASTEXITCODE
    $script:lastRc = $rc
    Write-Output (">>> {0} rc={1} (лог {2})" -f $Name, $rc, (Split-Path $Log -Leaf))
    Get-Content $Log -Tail 3
    $script:results += "{0} rc={1}" -f $Name, $rc
}

# --- Стадия 1: иглы правильности на Q4_K_M (приоритет пользователя), позиции start/mid/end ---
# Иглы обязаны мерить ОТБРАННЫЕ оси, поэтому в режиме -OnlyTune (пересъём подбора идёт раньше
# всего остального) они пропускаются: иначе вечер начался бы с четырёх прогонов на устаревших
# осях, которые после подбора всё равно пришлось бы переснимать.
if (-not $OnlyTune) {
$ports = @{ "64k" = 8191; "80k" = 8192; "96k" = 8193; "128k" = 8194; "160k" = 8195 }
foreach ($w in @("64k", "96k", "128k", "160k")) {
    Run-Stage -Name "иглы heretic-q4km $w" -Log "$logDir\queue2-needle-q4km-$w.log" -Cmd @(
        "-X", "utf8", $needle,
        "--cfg", "E:\tmp\grid16\grid16-heretic-q4km-$w.json",
        "--port", "$($ports[$w])", "--positions", "start,mid,end", "--runs", "2",
        "--max-tokens", "64", "--load-budget", "1800",
        "--out", "E:\tmp\needle-q4km-$w.jsonl")
    if ($script:lastRc -ne 0) {
        Write-Output "!!! иглы $w дали rc=$($script:lastRc) - продолжаем, причина в логе стадии"
    }
}
}

if ($OnlyNeedles) {
    Write-Output ($results -join "; ")
    exit 0
}

# --- Стадия 2: подбор осей Страты на 160k (решётка плана) для приоритетной модели ---
Run-Stage -Name "подбор strata heretic-q4km 160k" -Log "$logDir\queue2-tune-q4km.log" -Cmd @(
    "-X", "utf8", $carrier, "--run", "heretic-q4km", "--tune", "--legs", "strata",
    "--windows", "160k", "--tag", "tune", "--keep-going", "--max-minutes", "40")

# Пересъём осей приоритетной модели - единственный смысл режима -OnlyTune: дальше идут
# иглы и лесёнка, которые обязаны стоять ПОСЛЕ отобранных осей.
if ($OnlyTune) {
    Write-Output ("итог подбор-только: " + ($results -join "; "))
    exit $script:lastRc
}

# --- Стадия 3: подбор kat-iq4xs (самый лёгкий квант) и её же лесенка вверх ---
Run-Stage -Name "подбор strata kat-iq4xs 160k" -Log "$logDir\queue2-tune-iq4xs.log" -Cmd @(
    "-X", "utf8", $carrier, "--run", "kat-iq4xs", "--tune", "--legs", "strata",
    "--windows", "160k", "--tag", "tune", "--keep-going", "--max-minutes", "40")

Run-Stage -Name "лесенка kat-iq4xs вверх от 160k" -Log "$logDir\queue2-ladder-iq4xs.log" -Cmd @(
    "-X", "utf8", $carrier, "--run", "kat-iq4xs", "--ladder", "--reps", "3",
    "--ladder-step", "10240", "--ladder-limit", "6", "--tag", "ladder", "--keep-going")

# --- Финал: свод по артефакту ---
Run-Stage -Name "свод сетки" -Log "$logDir\queue2-report.log" -Cmd @("-X", "utf8", $carrier, "--report")

Write-Output ("итог очереди 2: " + ($results -join "; "))
exit 0
