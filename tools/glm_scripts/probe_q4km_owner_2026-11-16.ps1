# Кто владеет стадией подбора heretic-q4km вечером 16.11.
#
# Повод: планировщик очереди 2 зонд не нашёл, а у python-носителя подбора родителя нет.
# Код выхода из чужой фоновой оболочки это не опровергает и не подтверждает - мера обязана
# различать три состояния: «планировщик жив», «планировщик мёртв, носитель-сирота дописывает
# клетку» и «зонд не состоялся». Предыдущий зонд искал только powershell.exe и на pwsh дал бы
# ложное «мёртв».
param([switch]$Check)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$shells = @("powershell.exe", "pwsh.exe", "cmd.exe")
$rows = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
if ($rows.Count -lt 20) {
    Write-Output "ЗОНД НЕ СОСТОЯЛСЯ: список процессов пуст или обрезан ($($rows.Count) строк)"
    exit 2
}

Write-Output ("== планировщики очередей (все оболочки, строк процесса {0}) ==" -f $rows.Count)
$wanted = @{
    "2"  = "queue_step3plus";       "5" = "queue_needles_rest";  "7" = "queue_tune_strata_rest";
    "8"  = "queue_code_grid";       "9" = "queue_ladder_rest";   "10" = "queue_ladder_q4km_now";
    "11" = "queue_iq4xs_tail";      "1" = "queue_step1_step2";   "4" = "queue_llama_backfill"
}
$aliveNums = @()
foreach ($k in ($wanted.Keys | Sort-Object { [int]$_ })) {
    $hits = @($rows | Where-Object { $shells -contains $_.Name -and $_.CommandLine -match $wanted[$k] })
    if ($hits.Count -eq 0) { Write-Output ("  очередь {0,-3} НЕ ЖИВА" -f $k); continue }
    $aliveNums += $k
    foreach ($h in $hits) {
        $a = ""
        if ($h.CommandLine -match "-OnlyTune") { $a = " -OnlyTune" }
        Write-Output ("  очередь {0,-3} pid {1} созд. {2}{3}" -f $k, $h.ProcessId, $h.CreationDate.ToString("HH:mm:ss"), $a)
    }
}

Write-Output "== носители grid16 и их родители =="
$car = @($rows | Where-Object { $_.Name -match "python" -and $_.CommandLine -match "grid16_run_2026-11-16.py" })
if ($car.Count -eq 0) { Write-Output "  ни одного носителя - стенд свободен" }
foreach ($p in $car) {
    $par = @($rows | Where-Object { $_.ProcessId -eq $p.ParentProcessId })
    $parent = if ($par.Count -gt 0) { "{0}/{1}" -f $par[0].Name, $par[0].ProcessId } else { "СИРОТА" }
    $cmd = $p.CommandLine -replace "^.*grid16_run_2026-11-16.py", ""
    Write-Output ("  pid={0} созд.{1} родитель {2}{3}" -f $p.ProcessId, $p.CreationDate.ToString("HH:mm:ss"), $parent, $cmd)
}

Write-Output "== движки на портах =="
$eng = @($rows | Where-Object { $_.Name -match "llama-server|strata-q36" })
foreach ($e in $eng) {
    $tail = $e.CommandLine
    if ($tail.Length -gt 150) { $tail = $tail.Substring(0, 150) }
    Write-Output ("  {0} pid={1} созд.{2} {3}" -f $e.Name, $e.ProcessId, $e.CreationDate.ToString("HH:mm:ss"), $tail)
}
if ($eng.Count -eq 0) { Write-Output "  движков нет" }

Write-Output ("итог: живых планировщиков {0} из {1}" -f $aliveNums.Count, $wanted.Count)
exit 0
