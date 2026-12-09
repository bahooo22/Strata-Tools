# PID и полная командная строка процессов очередей и движков стенда - одним прогоном.
# Нужен потому, что queue_state обрезает CommandLine до 150 знаков и очереди различить нельзя.
#   powershell -File queue_pids_2026-11-16.ps1                # все метки
#   powershell -File queue_pids_2026-11-16.ps1 -OnlyQueues    # только powershell-очереди
# Ничего не останавливает и не пишет - только читает.
param([switch]$OnlyQueues, [string]$Kill = "")

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
# Реестр очередей СОБИРАЕТСЯ ИЗ КАТАЛОГА, а не перечисляется руками: список руками ослепил
# меру на две очереди (queue_ladder_q4km_now, queue_iq4xs_tail) по имени «нет в списке», и по
# этому слепому нулю вечер 16.11 был сделан ложный вывод «очередь 10 умерла». Сама эта мера
# исключается: её командная строка содержит её же имя, и она засчитывала бы себя.
$queueDir = $PSScriptRoot
# Глоб был с датой `queue_*_2026-11-16.ps1` и ослеп на очереди 17.11: в 02:29 он не показал
# живой PID 22812 (queue_eng1636_frame_2026-11-17.ps1), по чему я было решил, что очередь умерла.
$queueMarks = @(Get-ChildItem -LiteralPath $queueDir -Filter "queue_*.ps1" |
                Where-Object { $_.Name -ne "queue_pids_2026-11-16.ps1" } |
                ForEach-Object { $_.Name })
$carriers = @("apply_best_2026-11-16.py",
              "grid16_run_2026-11-16.py", "live_strata.py", "needle_run.py",
              "code_exec_2026-11-16.py", "llama-server", "strata-q36.exe")
$all = @($queueMarks) + $carriers
$want = if ($OnlyQueues) { $all | Where-Object { $_ -like "*.ps1" } } else { $all }

if ($Kill -ne "") {
    # Останов только по PID из этого же зонда и только powershell-очереди: живой замер движка
    # этим флагом убить нельзя, защита от опечатки в числе.
    $p = Get-CimInstance Win32_Process -Filter "ProcessId=$Kill" -ErrorAction SilentlyContinue
    if (-not $p) { Write-Output "kill: PID $Kill не найден - ничего не остановлено"; exit 2 }
    if ($p.Name -ne "powershell.exe") {
        Write-Output "kill: PID $Kill - это $($p.Name), а не очередь - остановлено НЕ будет"; exit 2
    }
    # Признак очереди - имя из собранного реестра, а не подстрока "glm*queue": фоновые копии
    # запускаются из каталога скриптов с ОТНОСИТЕЛЬНЫМ путём, и прежняя проверка отказывалась
    # снимать именно их (два дубля очереди 10/11 остались живы после первой попытки).
    $isQueue = @($queueMarks | Where-Object { $p.CommandLine -like "*$_*" }).Count -gt 0
    if (-not $isQueue) {
        Write-Output "kill: PID $Kill не похож на очередь вечера - остановлено НЕ будет"; exit 2
    }
    Write-Output "kill: останавливаю PID $Kill :: $($p.CommandLine.Substring(0, [Math]::Min(160, $p.CommandLine.Length)))"
    Stop-Process -Id $Kill -Force
    Start-Sleep -Seconds 2
    $after = Get-CimInstance Win32_Process -Filter "ProcessId=$Kill" -ErrorAction SilentlyContinue
    Write-Output ("kill: итог - {0}" -f $(if ($after) { "PID жив (ОСТАНОВКА НЕ СОСТОЯЛАСЬ)" } else { "PID остановлен" }))
    exit $(if ($after) { 1 } else { 0 })
}

. "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1"
# Инлайновый общий зонд: прежний дочерний powershell попадал в собственный запрос (в его
# командной строке живут все имена меток) и завышал число совпадений на 1-3.
$rows = Get-StandBusyRows -Marks $want
if ($null -eq $rows) { Write-Output "зонд не состоялся: CIM не вернул список"; exit 2 }
$lines = @($rows)
Write-Output "совпадений: $($lines.Count)"
foreach ($l in $lines) {
    $procId, $t, $name, $cmd = $l -split '\|', 4
    $mark = ($want | Where-Object { $cmd -like "*$_*" } | Select-Object -First 1)
    Write-Output ("  {0,-6} {1}  {2,-16} [{3}]" -f $procId, $t, $name, $mark)
    Write-Output ("         {0}" -f $cmd)
}

# Дубли одной очереди - это два прогона в один порт и одна VRAM: своя защита от этого в самих
# очередях не работает (своё имя в метки писать нельзя), поэтому различить копии может только
# внешняя мера. Код 1, а не печать: молчаливый дубль стоил вечером 16.11 трёх копий очереди 10.
$byMark = @{}
foreach ($l in $lines) {
    $procId, $t, $name, $cmd = $l -split '\|', 4
    foreach ($m in @($want | Where-Object { $_ -like "*.ps1" -and $cmd -like "*$_*" })) {
        $byMark[$m] = 1 + [int]$byMark[$m]
    }
}
$dups = @($byMark.Keys | Where-Object { $byMark[$_] -gt 1 } | Sort-Object)
foreach ($d in $dups) { Write-Output ("  ДУБЛЬ: {0} - копий {1}" -f $d, $byMark[$d]) }
if ($dups.Count -gt 0) {
    Write-Output ("дублей: {0} - снять лишние `-Kill <pid>`, старшую копию оставить" -f $dups.Count)
    exit 1
}
Write-Output "дублей очередей: 0"
