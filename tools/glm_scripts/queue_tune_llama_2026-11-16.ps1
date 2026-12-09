# Очередь 6 (шаг 3, нога llama): свип смещений --n-cpu-moe на максимальном окне рамки.
# Оси Страта снимаются очередью 2 (стадии 2-3); llama-нога в очереди не стояла вообще, хотя
# шаг 3 плана её требует (по 3 точки на модель). Порядок: сначала три coder-модели - по ним
# кодовые меры снимаются на ОТОБРАННЫХ осях, - затем две heretic.
# Просыпается после очередей 1-5: гейт считает живые движки и powershell-процессы всех очередей.
#   powershell -File queue_tune_llama_2026-11-16.ps1           # ждать и идти
#   powershell -File queue_tune_llama_2026-11-16.ps1 -Check    # разбор + зонд занятости
#   powershell -File queue_tune_llama_2026-11-16.ps1 -NoWait
# Коды: 0 - все стадии rc=0, 2 - стадия не состоялась или ожидание истекло.
param(
    [switch]$Check,
    [switch]$NoWait,
    [int]$WaitHours = 48,
    [string]$Window = "160k",
    [string]$Shifts = "0,3,-3",
    [int]$MaxMinutes = 60
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$py = "C:\Program Files\Python314\python.exe"
$S = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$SESS = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$carrier = "$S\grid16_run_2026-11-16.py"
$log = "$SESS\queue6-tune-llama.log"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

function Log([string]$m) {
    Add-Content -Path $log -Value $m -Encoding UTF8
    Write-Host $m
}

# Зонд - общий и инлайновый: дочерний powershell содержит текст запроса в своей командной
# строке и совпадает со всеми метками, то есть всегда даёт «занято» (правку мерил
# stand_probe_2026-11-16.ps1 -SelfTest: инлайн 0 против дочернего 1 на sentinel-метке).
. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
$marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "llama-server",
           "strata-q36.exe", "code_exec_2026-11-16.py", "serve.server",
           "queue_step1_step2_2026-11-16.ps1", "queue_step3plus_2026-11-16.ps1",
           "queue_step5_code_2026-11-16.ps1", "queue_llama_backfill_2026-11-16.ps1",
           # Добавлено 16.11 18:43, когда очередь была поднята впервые: без этих имён два
           # планировщика просыпаются в одну минуту после конца подбора Страты и встают в один
           # порт. Порядок по шагам плана: приоритетная лесёнка q4km и хвост kat-iq4xs, затем
           # Страта-подбор coder-моделей (7), и только потом эта llama-нога (шаг 3: «Страта -
           # быстрая и стабильная, llama упирается в RAM»). Очередь 7 с той же правки ждёт
           # ЭТУ очередь, а не наоборот: обратная стрелка была бы взаимная блокировка.
           "queue_ladder_q4km_now_2026-11-16.ps1", "queue_iq4xs_tail_2026-11-16.ps1",
           "queue_tune_strata_rest_2026-11-16.ps1")
    # Иглы (очередь 5) здесь убраны 16.11: шаг 5 требует качество НА подобранных осях,
    # поэтому иглы идут ПОСЛЕ подборов. Взаимное исключение стенда держат метки движков
    # (grid16_run, llama-server, strata-q36.exe), а не порядок ps1-имён.

function Get-StandBusy { Get-StandBusyCount -Marks $marks }

$fams = @("kat-iq4xs", "huihui-q5km", "kat-q5km", "heretic-q4km", "heretic-q5km")

if ($Check) {
    Log "check: файл разобран, меток занятости $($marks.Count)"
    Log "check: семейства подбора - $($fams -join ', '); смещения ncmoe $Shifts, окно $Window"
    $n = Get-StandBusy
    Log "check: зонд занятости вернул $n (0 = стенд свободен, -1 = зонд не состоялся)"
    if ($n -lt 0) { exit 2 }
    exit 0
}

Log "=== очередь 6 старт $(Get-Date -Format 'HH:mm:ss') ==="
if (-not $NoWait) {
    $deadline = (Get-Date).AddHours($WaitHours)
    while ($true) {
        $busy = Get-StandBusy
        if ($busy -lt 0) { Log "зонд занятости не состоялся - идти вслепую нельзя"; exit 2 }
        if ($busy -eq 0) { break }
        if ((Get-Date) -gt $deadline) {
            Log "ожидание стенда исчерпано ($WaitHours ч), занято процессов: $busy"; exit 2
        }
        Start-Sleep -Seconds 240
    }
}
Log "стенд свободен $(Get-Date -Format 'HH:mm:ss')"

$rcAll = 0
foreach ($fam in $fams) {
    $stageLog = "$SESS\queue6-tune-$fam-llama.log"
    Log "[tune-llama $fam] $(Get-Date -Format 'HH:mm:ss') :: --tune --legs llama --windows $Window --tune-ncmoe $Shifts"
    & $py -X utf8 $carrier --run $fam --tune --legs llama --windows $Window --tune-ncmoe $Shifts `
        --tag tune --keep-going --max-minutes $MaxMinutes *> $stageLog
    $rc = $LASTEXITCODE
    Log "[tune-llama $fam] rc=$rc (лог $(Split-Path $stageLog -Leaf))"
    Get-Content $stageLog -Tail 2 | ForEach-Object { Log "  | $_" }
    if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }
    Start-Sleep -Seconds 30
}

& $py -X utf8 "$S\grid16_summary_2026-11-16.py" --md "$SESS\summary-five-columns-draft.md" *>> $log
Log "[свод] rc=$LASTEXITCODE"
Log "=== очередь 6 финал rc=$rcAll $(Get-Date -Format 'HH:mm:ss') ==="
exit $rcAll
