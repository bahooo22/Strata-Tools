# Отвязанный запуск спящих очередей вечера 16.11 с контролем живости.
#
# Обычный запуск из фоновой оболочки даёт молчаливую смерть: очередь 10 стартовала 17:50:27,
# успела напечатать только баннер и исчезла вместе с родителем - ни стадии, ни строки ошибки в
# логе. Start-Process отрывает процесс от оболочки, а контроль через $AliveCheckSec секунд
# отличает «запустилась и спит» от «умерла сразу» - без этого очередь можно считать живой часами.
#
#   powershell -File relaunch_sleepers_2026-11-16.ps1                       # список по умолчанию
#   powershell -File relaunch_sleepers_2026-11-16.ps1 -Queues 10,11         # выборочно
#   powershell -File relaunch_sleepers_2026-11-16.ps1 -DryRun               # только разбор вызова
#
# Коды: 0 - все запущенные живы через контрольную паузу, 1 - кто-то умер, 2 - очередь не найдена
# или старт не состоялся.
param(
    [string[]]$Queues = @("10", "11"),
    [int]$AliveCheckSec = 20,
    [switch]$DryRun
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
# Вызов через -File передаёт "10,11" ОДНОЙ строкой: массив параметров PowerShell расщепляет
# только при вызове из сессии. Без расщепления список «не найден в реестре» и запуск
# отменяется - молча, ничего не сняв.
$Queues = @($Queues | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } |
            Where-Object { $_ })
$scripts = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$logDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"

# Короткие номера вечеров - в фактические файлы и аргументы. Аргументы писать сюда, а не в
# вызов: очередь 2 без -OnlyTune снимает иглы раньше подбора (дефект порядка, почин 17:45).
$known = @{
    "1"  = @{ file = "queue_step1_step2_2026-11-16.ps1"; args = @() }
    "2"  = @{ file = "queue_step3plus_2026-11-16.ps1"; args = @("-OnlyTune") }
    "4"  = @{ file = "queue_llama_backfill_2026-11-16.ps1"; args = @() }
    # Очередь 6 (llama-нога подбора) держат в метках пять очередей: 5, 7, 8, 9 и сама 7 -
    # подбор coder-моделей. Пока её нет среди живых процессов, нижняя часть графика стоит
    # навсегда, даже когда стенд свободен.
    "6"  = @{ file = "queue_tune_llama_2026-11-16.ps1"; args = @() }
    "5"  = @{ file = "queue_needles_rest_2026-11-16.ps1"; args = @() }
    "7"  = @{ file = "queue_tune_strata_rest_2026-11-16.ps1"; args = @() }
    "8"  = @{ file = "queue_code_grid_2026-11-16.ps1"; args = @() }
    # Список лесёнок 22:0x: kat-iq4xs ДОБАВЛЕН (её ступень 160k в 19:09 не была измерена -
    # прогон очереди 11 оборвался на отказе носителя «nvidia-smi не ответил», а не на вердикте),
    # heretic-q4km ИЗ СПИСКА ИЗЯТ: её снимает очередь 10 в приоритете, две копии на одном порту
    # дают отказ гейта и потерю двух снимков.
    "9"  = @{ file = "queue_ladder_rest_2026-11-16.ps1"
              args = @("-FamsCsv", "kat-iq4xs,kat-q5km,huihui-q5km,heretic-q5km") }
    "10" = @{ file = "queue_ladder_q4km_now_2026-11-16.ps1"; args = @() }
    "11" = @{ file = "queue_iq4xs_tail_2026-11-16.ps1"; args = @() }
    # Сторож снятия llama-добора - не очередь, но отрывать от оболочки его надо так же:
    # запуск из фоновой shell даёт молчаливую смерть после первой же печати.
    "watch" = @{ file = "queue4_stop_after_128k_2026-11-16.ps1"; args = @() }
}

$rc = 0
$started = [System.Collections.Generic.List[object]]::new()
foreach ($q in $Queues) {
    if (-not $known.ContainsKey($q)) {
        Write-Output "очереди $q нет в реестре - запуск отменён"; $rc = 2; continue
    }
    $path = Join-Path $scripts $known[$q].file
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Output "нет файла очереди ${q}: $path"; $rc = 2; continue
    }
    $outFile = Join-Path $logDir ("relaunch-q{0}.out" -f $q)
    $errFile = Join-Path $logDir ("relaunch-q{0}.err" -f $q)
    $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $path) + $known[$q].args
    Write-Output ("запуск {0}: {1} {2}" -f $q, (Split-Path $path -Leaf), ($known[$q].args -join ' '))
    if ($DryRun) { continue }
    try {
        $p = Start-Process -FilePath "powershell.exe" -ArgumentList $argList -WindowStyle Hidden `
                           -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru
    } catch {
        Write-Output "  СТАРТ НЕ СОСТОЯЛСЯ: $($_.Exception.Message)"; $rc = 2; continue
    }
    $started.Add([pscustomobject]@{Q = $q; Pid = $p.ProcessId; Leaf = (Split-Path $path -Leaf)
                                   Out = $outFile; Err = $errFile; File = $path})
}

if ($DryRun -or $started.Count -eq 0) { exit $rc }

Write-Output "контроль живости через $AliveCheckSec с ..."
Start-Sleep -Seconds $AliveCheckSec
foreach ($s in $started) {
    # Пустой ProcessId у -PassThru - отдельная причина отказа, а не «умерла»: WQL с пустым
    # числом не разбирается, SilentlyContinue проглатывает ошибку и прежний код печатал
    # «УМЕРЛА» по живой очереди (16.11 18:40, очередь 6 - pid в строке вывода пустой, а
    # powershell с тем же -File живёт и пишет баннер). Живость по имени файла - резервный путь.
    $alive = @()
    if ($s.Pid) {
        $alive = @(Get-CimInstance Win32_Process -Filter "ProcessId=$($s.Pid)" -ErrorAction SilentlyContinue)
        $how = "pid $($s.Pid)"
    }
    if (@($alive).Count -eq 0) {
        $byName = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
                   Where-Object { $_.Name -match "powershell" -and $_.CommandLine -match [regex]::Escape($s.Leaf) })
        if (@($byName).Count -gt 0) {
            $alive = $byName
            $how = "имени файла (pid $($s.Pid) не вернулся или процесс сменился)"
        }
    }
    $tail = @()
    if (Test-Path -LiteralPath $s.Out) { $tail = @(Get-Content -LiteralPath $s.Out -Encoding UTF8 -Tail 2) }
    $errTail = @()
    if (Test-Path -LiteralPath $s.Err) { $errTail = @(Get-Content -LiteralPath $s.Err -Encoding UTF8 -Tail 3) }
    if (@($alive).Count -eq 0) {
        $rc = 1
        Write-Output ("  очередь {0,-3} УМЕРЛА :: файл {1} (искали по pid и по имени)" -f $s.Q, $s.Leaf)
        foreach ($l in $errTail) { if ($l.ToString().Trim()) { Write-Output "    err: $l" } }
        foreach ($l in $tail) { if ($l.ToString().Trim()) { Write-Output "    out: $l" } }
    } else {
        $cmd = "$($alive[0].CommandLine)"
        Write-Output ("  очередь {0,-3} живёт по {1}, создан {2} :: {3}" -f `
                      $s.Q, $how, $alive[0].CreationDate.ToString('HH:mm:ss'), $cmd.Substring(0, [Math]::Min(120, $cmd.Length)))
    }
}
Write-Output ("итог запуска: {0} очередей, код {1}" -f $started.Count, $rc)
exit $rc
