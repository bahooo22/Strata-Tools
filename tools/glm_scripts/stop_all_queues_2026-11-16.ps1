<#
    Снятие ВСЕХ моих очередей съёмки, их python-носителей и осиротевших движков.

    Основание (указание пользователя 15:2x: «остановил прогны у нас обеих и требует чёткой
    очерёдности»; замер соседнего сеанса 15:26 показал обратное). Мерка 15:27:24:
    планировщики queue_needles_rest / queue_tune_llama / queue_tune_strata_rest / queue_code_grid /
    queue_llama_backfill живы с 14:14-14:15 и НОВЫЙ python-носитель kat-q5km стартовал в 15:25:51,
    то есть это не осколки, а самоподнимающиеся стадии: снятие одного носителя даёт очереди
    поднять следующий. Поэтому снимаем планировщик ПЕРВЫМ, затем носитель, затем движок.

    Что НЕ трогаем (чужая зона, договорённость 12:12Z):
      - компиляторы nvcc/cl/cmake/ninja и любые процессы с меткой sync1636/sync1806/kit502;
      - собственный PID (иначе фильтр '-File queue_' ловит этот же скрипт - тот дефект,
        о котором соседний сеанс сообщил в П1).

    Вызов:  powershell -File stop_all_queues_2026-11-16.ps1 [-Check] [-DryRun]
#>
param(
    [switch]$Check,
    [switch]$DryRun
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"
$logDir = Join-Path $glm "2026-11-16_session"
$log = Join-Path $logDir "stop-all-queues.log"

function Log([string]$Message) {
    Add-Content -LiteralPath $log -Encoding utf8 -Value $Message
    Write-Host $Message
}

function Get-All {
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    if ($all.Count -lt 20) { return $null }
    return $all
}

function Rows([scriptblock]$Filter) {
    $all = Get-All
    if ($null -eq $all) {
        Log "  ЗОНД НЕ СОСТОЯЛСЯ: список процессов пуст"
        return @()
    }
    @($all | Where-Object $Filter | ForEach-Object {
        $cl = [string]$_.CommandLine
        [pscustomobject]@{
            Pid = $_.ProcessId; Name = $_.Name; Created = $_.CreationDate
            Cmd = $cl; Short = $cl.Substring(0, [Math]::Min(140, $cl.Length))
        }
    })
}

# Метки моих очередей: планировщик queue_*.ps1, python-носитель grid16/live_/needle_/code_,
# движки, поднятые носителями. Чужие метки исключаются явно.
$FOREIGN = @("sync1636", "sync1806", "kit502", "nvcc", "cl.exe", "cmake", "ninja", "pack_kit")

function Is-Foreign([string]$Cmd) {
    foreach ($f in $FOREIGN) { if ($Cmd -like "*$f*") { return $true } }
    return $false
}

# Одиночный PSCustomObject не даёт .Count (в PS 5.1 это пусто, а не 1), поэтому все четыре
# выборки оборачиваем в @() на месте присваивания, иначе строка «до» печатает пробелы.
$queues = @(Rows { $_.Name -eq "powershell.exe" -and $_.ProcessId -ne $PID -and `
                 [string]$_.CommandLine -like "*queue_*2026-11-16.ps1*" -and -not (Is-Foreign ([string]$_.CommandLine)) })
$carriers = @(Rows { $_.Name -eq "python.exe" -and (
                    [string]$_.CommandLine -like "*grid16_run_2026-11-16.py*" -or
                    [string]$_.CommandLine -like "*live_strata.py*" -or
                    [string]$_.CommandLine -like "*needle_run.py*" -or
                    [string]$_.CommandLine -like "*needle_160k_256k.py*" -or
                    [string]$_.CommandLine -like "*code_exec_2026-11-16.py*" -or
                    [string]$_.CommandLine -like "*coder_grid_2026-11-11.py*"
                 ) -and -not (Is-Foreign ([string]$_.CommandLine)) })
$engines = @(Rows { ($_.Name -eq "strata-q36.exe" -or $_.Name -eq "llama-server.exe" -or $_.Name -eq "llama-mtmd-cli.exe") `
                  -and -not (Is-Foreign ([string]$_.CommandLine)) })

Log ""
Log "=== снятие очередей съёмки, $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) ==="
Log ("  до: планировщиков {0}, python-носителей {1}, движков {2}" -f $queues.Count, $carriers.Count, $engines.Count)
foreach ($p in $queues)   { Log ("  очередь  pid={0} старт {1}  {2}" -f $p.Pid, $p.Created.ToString('HH:mm:ss'), $p.Short) }
foreach ($p in $carriers) { Log ("  носитель pid={0} старт {1}  {2}" -f $p.Pid, $p.Created.ToString('HH:mm:ss'), $p.Short) }
foreach ($p in $engines)  { Log ("  движок   pid={0} старт {1}  {2}" -f $p.Pid, $p.Created.ToString('HH:mm:ss'), $p.Short) }

$chroot = @(Rows { $_.Name -eq "pwsh.exe" -and [string]$_.CommandLine -like "*sync1636*" })
Log ("  чужая сборка (не трогаем): процессов с меткой sync1636 = {0}" -f $chroot.Count)

if ($Check) {
    Log "  РЕЖИМ ПРОВЕРКИ: ничего не остановлено"
    exit 0
}
if ($DryRun) { Log "  РЕЖИМ DRY RUN: ничего не остановлено" ; exit 0 }

foreach ($p in $queues) {
    Stop-Process -Id $p.Pid -Force -ErrorAction Continue
    Log ("    остановлен планировщик pid={0}" -f $p.Pid)
}
Start-Sleep -Seconds 2
foreach ($p in $carriers) {
    Stop-Process -Id $p.Pid -Force -ErrorAction Continue
    Log ("    остановлен носитель pid={0} (дети: снимаем следом)" -f $p.Pid)
}
Start-Sleep -Seconds 3
foreach ($p in $engines) {
    Stop-Process -Id $p.Pid -Force -ErrorAction Continue
    Log ("    остановлен движок pid={0}" -f $p.Pid)
}
Start-Sleep -Seconds 3

$q2 = @(Rows { $_.Name -eq "powershell.exe" -and $_.ProcessId -ne $PID -and [string]$_.CommandLine -like "*queue_*2026-11-16.ps1*" })
$c2 = @(Rows { $_.Name -eq "python.exe" -and [string]$_.CommandLine -like "*grid16_run_2026-11-16.py*" })
$e2 = @(Rows { $_.Name -eq "strata-q36.exe" -or $_.Name -eq "llama-server.exe" })
Log ("  после: планировщиков {0}, носителей grid16 {1}, движков {2}" -f $q2.Count, $c2.Count, $e2.Count)
$syn = @(Rows { [string]$_.CommandLine -like "*sync1636*" })
Log ("  чужая сборка нетронута: процессов с меткой sync1636 = {0}" -f $syn.Count)
if ($q2.Count -eq 0 -and $c2.Count -eq 0 -and $e2.Count -eq 0) {
    Log "  ИТОГ: стенд пуст, компиляцию можно поднимать"
    exit 0
}
Log "  ИТОГ: остались живые копии - перечислить выше, повторить прогон"
exit 1
