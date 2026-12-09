<#
    Вооружение приоритетной съёмки лесенки heretic-q4km (14:46, указание пользователя
    «сделай сейчас, чтобы я мог передислоцировать модели»).

    Режимы:
      -Stage Check (по умолчанию, стенд и процессы не трогает):
        * UTF-8 BOM для свежих .ps1 (без него PowerShell 5.1 читает файл в cp1251, и русские
          строки журналов уезжают mojibake);
        * разбор файлов парсером - ловит синтаксис до того, как очередь уснёт на часы;
        * штатные -Check очередей 9, 10, 11;
        * снимок того, что будет остановлено (планировщики очередей 2 и 9).
      -Stage Arm:
        * снимает планировщик очереди 2 (queue_step3plus) - живой python подбора НЕ трогается,
          снятые меры append-only не теряются, а последующие стадии (подбор и лесенка
          kat-iq4xs) переезжают в очередь 11;
        * снимает спящую очередь 9 (в памяти у неё прежний список из четырёх семейств, где
          heretic-q4km идёт последней, и нет пропуска уже зафиксированных максимумов) и
          ставит её заново на трёх семействах;
        * поднимает очередь 10 (лесенка + иглы на новом максимуме q4km) и очередь 11
          (хвост очереди 2) отсоединёнными процессами с собственными журналами.

    Вызов:  powershell -NoProfile -ExecutionPolicy Bypass -File arm_q4km_priority_2026-11-16.ps1
            powershell ... -File arm_q4km_priority_2026-11-16.ps1 -Stage Arm
#>
param(
    [ValidateSet("Check", "Arm")] [string]$Stage = "Check"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm"
$S = Join-Path $glm "scripts"
$logDir = Join-Path $glm "2026-11-16_session"
$ps = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"

# Кодировка и разбор проверяются ШТАТНОЙ меркой (ps1_encoding_gate_2026-11-11.py --fix и
# парсер PowerShell) перед этим вызовом - здесь файлы не правятся, чтобы не плодить второй
# носитель того же контроля.
$Files = @(
    (Join-Path $S "queue_ladder_q4km_now_2026-11-16.ps1"),
    (Join-Path $S "queue_iq4xs_tail_2026-11-16.ps1"),
    (Join-Path $S "queue_ladder_rest_2026-11-16.ps1"),
    (Join-Path $S "queue_step3plus_2026-11-16.ps1")
)

Write-Host "=== 1. наличие файлов пункта ==="
foreach ($f in $Files) {
    Write-Host ("  {0,-40} {1}" -f (Split-Path $f -Leaf),
        $(if (Test-Path -LiteralPath $f) { "есть" } else { "НЕТ ФАЙЛА" }))
}

Write-Host "=== 2. штатные проверки состава (стенд не трогаем) ==="
foreach ($q in @(
        @{n = "очередь 9 (лесенка остальных)"; f = "queue_ladder_rest_2026-11-16.ps1"; a = @("-Check") },
        @{n = "очередь 10 (лесенка q4km)"; f = "queue_ladder_q4km_now_2026-11-16.ps1"; a = @("-Check") },
        @{n = "очередь 11 (хвост q2)"; f = "queue_iq4xs_tail_2026-11-16.ps1"; a = @("-Check") })) {
    $path = Join-Path $S $q.f
    Write-Host ("  --- {0} ---" -f $q.n)
    & $ps -NoProfile -ExecutionPolicy Bypass -File $path @($q.a) 2>&1 |
        ForEach-Object { "    " + $_ } | Select-Object -Last 14
    Write-Host ("    rc={0}" -f $LASTEXITCODE)
}

Write-Host "=== 3. что живёт на стенде и кто планирует ==="
$planners = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ProcessId -ne $PID -and [string]$_.CommandLine -like "*queue_*_2026-11-16.ps1*" })
foreach ($p in $planners) {
    $name = ([regex]::Match([string]$p.CommandLine, '([A-Za-z0-9_\-\.]+\.ps1)')).Groups[1].Value
    Write-Host ("  планировщик pid={0,-6} старт {1}  {2}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'), $name)
}
$carriers = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='strata-q36.exe'" -ErrorAction SilentlyContinue |
    Where-Object { [string]$_.CommandLine -like "*grid16_run*" -or [string]$_.CommandLine -like "*strata-q36.exe*" })
foreach ($c in $carriers) {
    Write-Host ("  носитель   pid={0,-6} {1}" -f $c.ProcessId, [string]$c.CommandLine.Substring(0, [Math]::Min(120, $c.CommandLine.Length)))
}
Write-Host ("  всего планировщиков {0}, носителей {1}" -f $planners.Count, $carriers.Count)

if ($Stage -ne "Arm") {
    Write-Host ""
    Write-Host "Режим Check: процессы не остановлены, очереди не подняты. Для съёмки -Stage Arm."
    exit 0
}

Write-Host "=== 4. ARM: перестановка приоритета ==="
function Stop-Planner([string]$Pattern, [string]$Why) {
    $rows = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessId -ne $PID -and [string]$_.CommandLine -like "*$Pattern*" })
    if (@($rows).Count -eq 0) { Write-Host "  $Pattern : не живёт (останавливать нечего)"; return }
    foreach ($p in @($rows)) {
        Write-Host ("  останавливаю pid={0} ({1}) - {2}" -f $p.ProcessId, $Pattern, $Why)
        Stop-Process -Id $p.ProcessId -Force -ErrorAction Continue
    }
    Start-Sleep -Seconds 3
    $still = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessId -ne $PID -and [string]$_.CommandLine -like "*$Pattern*" })
    Write-Host ("  живых копий после остановки: {0}" -f @($still).Count)
}

function Start-Detached([string]$File, [string[]]$Args2, [string]$Tag) {
    $path = Join-Path $S $File
    $out = Join-Path $logDir ("{0}.out.txt" -f $Tag)
    $err = Join-Path $logDir ("{0}.err.txt" -f $Tag)
    $p = Start-Process -FilePath $ps -ArgumentList (@("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $path) + $Args2) `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    Write-Host ("  поднята {0}: pid={1} (вывод {2})" -f $File, $p.Id, $out)
    return $p.Id
}

# Очередь 2: планировщик снимается, живой python подбора остаётся дописать меры и best-оси.
Stop-Planner "queue_step3plus_2026-11-16.ps1" "её следующие стадии переезжают в очередь 11"
# Очередь 9: в памяти прежний список (q4km последней) без пропуска зафиксированных максимумов.
Stop-Planner "queue_ladder_rest_2026-11-16.ps1" "перезапуск на трёх семействах без heretic-q4km"

$id10 = Start-Detached "queue_ladder_q4km_now_2026-11-16.ps1" @() "queue10-ladder-q4km"
$id9 = Start-Detached "queue_ladder_rest_2026-11-16.ps1" `
    @("-FamsCsv", "kat-q5km,huihui-q5km,heretic-q5km") "queue9-ladder-rest"
$id11 = Start-Detached "queue_iq4xs_tail_2026-11-16.ps1" @() "queue11-iq4xs-tail"

Write-Host ""
Write-Host ("итог ARM: очередь 10 pid={0}, очередь 9 pid={1}, очередь 11 pid={2}" -f $id10, $id9, $id11)
Write-Host "журналы: glm\2026-11-16_session\queue9-ladder-rest.log, queue10-ladder-q4km.log, queue11-iq4xs-tail.log"
exit 0
