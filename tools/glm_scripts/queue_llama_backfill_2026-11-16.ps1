# Очередь 4 (llama-добор шага 2): клетки llama-ноги без меры + переснимок точки, годность
# которой съедено вытеснением страниц. Просыпается ПОСЛЕ очередей 1-3: гейт считает и живые
# движки, и powershell-процессы всех трёх очередей, поэтому не встанет с ними в один порт
# (8130-8194) и не удвоит RAM-гейт.
#   powershell -File queue_llama_backfill_2026-11-16.ps1            # ждать и идти
#   powershell -File queue_llama_backfill_2026-11-16.ps1 -Check     # разбор файла + зонд
#   powershell -File queue_llama_backfill_2026-11-16.ps1 -NoWait    # стенд уже проверен
# Коды: 0 - все стадии отдали rc=0, 2 - стадия не состоялась или ожидание истекло.
param(
    [switch]$Check,
    [switch]$NoWait,
    [int]$WaitHours = 30
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$py = "C:\Program Files\Python314\python.exe"
$carrier = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py"
$gap = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_gap_2026-11-16.py"
$SESS = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$log = "$SESS\queue4-llama-backfill.log"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

function Log([string]$m) {
    Add-Content -Path $log -Value $m -Encoding UTF8
    Write-Host $m
}

# Метки занятости: процессы замера плюс носители очередей. Своё имя не упоминаем - иначе
# вторая копия этого же скрипта блокировала бы первую. СПИСОК - только предшественники (очередь 1):
# очереди 2 (queue_step3plus) и 3 (queue_step5_code) идут ПОСЛЕ меня и ждут моей смерти, поэтому
# их имена здесь дали бы взаимную блокировку - мерка queue_marks_gate нашла ровно этот цикл 4->2->4.
$marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "llama-server",
           "strata-q36.exe", "code_exec_2026-11-16.py", "serve.server",
           "queue_step1_step2_2026-11-16.ps1")

# Зонд - общий и инлайновый: дочерний powershell содержит текст запроса в своей командной
# строке и совпадает со всеми метками, то есть всегда даёт «занято» (мерка -
# stand_probe_2026-11-16.ps1 -SelfTest). Свой PID исключается там же.
. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
function Get-StandBusy { Get-StandBusyCount -Marks $marks }

if ($Check) {
    Log "check: файл разобран, меток занятости $($marks.Count)"
    $n = Get-StandBusy
    Log "check: зонд занятости вернул $n (0 = стенд свободен, -1 = зонд не состоялся)"
    if ($n -lt 0) { exit 2 }
    exit 0
}

Log "=== очередь 4 старт $(Get-Date -Format 'HH:mm:ss') ==="
if (-not $NoWait) {
    $deadline = (Get-Date).AddHours($WaitHours)
    while ($true) {
        $busy = Get-StandBusy
        if ($busy -lt 0) {
            Log "зонд занятости не состоялся - идти вслепую нельзя"
            exit 2
        }
        if ($busy -eq 0) { break }
        if ((Get-Date) -gt $deadline) {
            Log "ожидание стенда исчерпано ($WaitHours ч), занято процессов: $busy"
            exit 2
        }
        Start-Sleep -Seconds 180
    }
}
Log "стенд свободен $(Get-Date -Format 'HH:mm:ss')"

$rcAll = 0
function Invoke-Stage {
    param([string]$Name, [string[]]$Tail, [string]$LogName)
    Log "[$Name] $(Get-Date -Format 'HH:mm:ss') :: $($Tail -join ' ')"
    & $py -X utf8 @Tail *>> "$SESS\$LogName"
    $rc = $LASTEXITCODE
    Log "[$Name] rc=$rc (лог $LogName)"
    return $rc
}

# По мерке пробела (grid16_gap_2026-11-16.py, 16.11 17:15): нога Страты закрыта 25/25, все
# 12 незакрытых клеток - на ноге llama: 6 пустых (kat-q5km 80k/96k/128k/160k, huihui 128k/160k)
# и 6 cliff, где запись есть, но это не скорость модели, а вытеснение страниц (heretic-q5km
# 128k 283 pp и 160k 56 pp, huihui 80k 246 и 96k 72, kat-iq4xs 64k 418 и 160k 168 - от 0,07 до
# 0,31 pp Страты той же клетки при пороге носителя 0,5). Поэтому стадии идут ВСЕЙ НОГОЙ с
# `--skip-covered`: предикат сам пропускает 38 закрытых клеток и снимает ровно 12. Прежняя
# редакция очереди перечисляла окна вручную и тем самым молча пропускала четыре cliff-клетки
# (huihui 80k, heretic-q5km 128k/160k, kat-iq4xs 64k/160k), а пересъём закрытой клетки сжигал
# часы GPU, запрещённые планом.
$rc = Invoke-Stage -Name "контроль меры пробела (синтетика)" -LogName "queue4-gap-selftest.log" -Tail @(
    $gap, "--selftest")
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }
$rc = Invoke-Stage -Name "пробел до добора (артефакт)" -LogName "queue4-gap-before.log" -Tail @($gap)
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }

foreach ($fam in @("huihui-q5km", "kat-q5km", "heretic-q5km", "kat-iq4xs")) {
    $rc = Invoke-Stage -Name "$fam llama, незакрытые клетки" -LogName "queue4-$fam-llama.log" -Tail @(
        $carrier, "--run", $fam, "--legs", "llama", "--tag", "retry-llama",
        "--skip-covered", "--keep-going", "--max-minutes", "60")
    if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }
}

# kat-q5km llama 64k: единственная мерка 684,86 pp / 16,76 tg начата в 15:28:53, то есть за
# 7 секунд до старта компиляции, и закончилась уже под ней - носитель помечает её «под
# сомнением», но по правилу пользователя (граница по СТАРТУ) не отсеивает. Медиана клетки из
# двух точек была бы средним грязного и чистого, поэтому добираем до ТРЁХ мерок: нечётное
# число и одна выбитая точка означают медиану по чистым. Повторный запуск очереди здесь
# ничего не снимет - `--skip-covered` при --reps 3 увидит 3 из 3.
$rc = Invoke-Stage -Name "kat-q5km llama 64k добор до 3 мерок" -LogName "queue4-katq5km-64k.log" -Tail @(
    $carrier, "--run", "kat-q5km", "--legs", "llama", "--windows", "64k", "--reps", "3",
    "--tag", "repeat", "--skip-covered", "--keep-going", "--max-minutes", "60")
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }

$rc = Invoke-Stage -Name "пробел после добора" -LogName "queue4-gap-after.log" -Tail @($gap)
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }

$rc = Invoke-Stage -Name "свод сетки" -LogName "queue4-report.log" -Tail @($carrier, "--report")
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }

Log "=== очередь 4 финал rc=$rcAll $(Get-Date -Format 'HH:mm:ss') ==="
exit $rcAll
