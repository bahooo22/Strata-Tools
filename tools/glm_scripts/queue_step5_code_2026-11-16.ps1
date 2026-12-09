# Очередь 3 (шаг 5): кодовые меры трёх coder-моделей - доля пройденных автотестов и
# близость объяснения к fp32. Стартует, когда стенд свободен И предыдущие очереди закончены:
# меры качества снимаются на отобранных осях и на новом максимуме лесенки.
#   powershell -File queue_step5_code_2026-11-16.ps1            # ждать и идти
#   powershell -File queue_step5_code_2026-11-16.ps1 -Check     # только разбор файла
#   powershell -File queue_step5_code_2026-11-16.ps1 -NoWait    # пропустить ожидание стенда
# Коды: 0 - все стадии зелёные, 1 - стадия отдала rc=1, 2 - стадия не состоялась.
param(
    [switch]$Check,
    [switch]$NoWait,
    [int]$WaitHours = 24,
    [string]$ProbeWindow = "64k"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$py = "C:\Program Files\Python314\python.exe"
$S = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$SESS = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
$PROF = "E:\tmp\grid16"
$log = "$SESS\queue3-code.log"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

# Write-Host, а не Tee-Object: Tee кладёт строки в поток вывода функции, и `return $rc`
# вернулся бы массивом из двух строк и числа.
function Log([string]$m) {
    Add-Content -Path $log -Value $m -Encoding UTF8
    Write-Host $m
}

# Занятость мерится по фактическим командным строкам процессов, а не по таймеру: очередь 2
# пишет JSONL часами, и наложение её стадии стоило бы обеим очередям одни и те же порт и VRAM.
$marks = @("grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py", "llama-server",
           "strata-q36.exe", "code_exec_2026-11-16.py", "serve.server", "grid_sweep.py",
           "queue_step1_step2_2026-11-16.ps1", "queue_step3plus_2026-11-16.ps1")

function Get-StandBusy {
    # Join-String есть только в PowerShell 7+, а здесь 5.1 - склейка через -join.
    $cond = ($marks | ForEach-Object { "(`$c -like '*$_*')" }) -join " -or "
    $ps = "(Get-CimInstance Win32_Process | Where-Object { `$_.CommandLine } | Where-Object { " +
         "`$c = `$_.CommandLine; $cond } | Measure-Object).Count"
    $out = & powershell -NoProfile -Command $ps 2>&1
    if ($LASTEXITCODE -ne 0) { return -1 }
    return [int]("$out".Trim())
}

if ($Check) {
    Log "check: файл разобран, меток занятости $($marks.Count)"
    $n = Get-StandBusy
    Log "check: зонд занятости вернул $n (0 = стенд свободен, -1 = зонд не состоялся)"
    if ($n -lt 0) { exit 2 }
    exit 0
}

Log "=== очередь 3 старт $(Get-Date -Format 'HH:mm:ss') ==="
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
        Start-Sleep -Seconds 120
    }
}
Log "стенд свободен $(Get-Date -Format 'HH:mm:ss')"

$rcAll = 0
function Invoke-Stage {
    param([string]$Name, [string[]]$Tail)
    Log "[$Name] $(Get-Date -Format 'HH:mm:ss') :: $($Tail -join ' ')"
    & $py -X utf8 @Tail *>> $log
    $rc = $LASTEXITCODE
    Log "[$Name] rc=$rc"
    return $rc
}

# Новое максимум-окно каждой модели берётся из профиля, который зафиксировала лесенка; если
# лесенка ещё не дошла - мера идёт по верху рамки 160k, и это видно в имени стадии.
function Get-MaxWindow {
    param([string]$Fam)
    $p = Join-Path $PROF "grid16-$Fam-maxwin.json"
    if (Test-Path $p) {
        try {
            $w = (Get-Content -Raw -Encoding UTF8 $p | ConvertFrom-Json).max_window
            if ($w) { return "$w" }
        } catch { }
    }
    return "160k"
}

foreach ($fam in @("kat-iq4xs", "huihui-q5km", "kat-q5km")) {
    $win = Get-MaxWindow $fam
    $rc = Invoke-Stage -Name "exec-$fam-$win" -Tail @("$S\code_exec_2026-11-16.py", "--mode", "exec",
                                                      "--run", $fam, "--window", $win,
                                                      "--tag", "code-$win", "--keep-going")
    if ($rc -eq 1) { $rcAll = 1 } elseif ($rc -eq 2 -and $rcAll -eq 0) { $rcAll = 2 }
    Start-Sleep -Seconds 30
}

# Узкая мера (близость объяснения к fp32) требует KV fp32 в том же окне - проверяет сама
# стадия: если движок откажется грузиться, в журнале останется дословный отказ, а не
# молчаливая подмена окна.
$rc = Invoke-Stage -Name "probe-kat-iq4xs-$ProbeWindow" -Tail @(
    "$S\code_exec_2026-11-16.py", "--mode", "probe", "--run", "kat-iq4xs",
    "--window", $ProbeWindow, "--tag", "code-probe", "--keep-going")
if ($rc -eq 1) { $rcAll = 1 } elseif ($rc -eq 2 -and $rcAll -eq 0) { $rcAll = 2 }

$rc = Invoke-Stage -Name "report" -Tail @("$S\grid16_run_2026-11-16.py", "--report")
if ($rc -ne 0 -and $rcAll -eq 0) { $rcAll = 2 }

Log "=== очередь 3 финал rc=$rcAll $(Get-Date -Format 'HH:mm:ss') ==="
exit $rcAll
