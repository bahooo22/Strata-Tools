# Дедлайны ожидания стенда у спящих очередей вечера 16.11.
#
# Опасность парковки: очередь, ждущая освобождения стенда, обязана дожить до него. У каждой
# очереди свой потолок ожидания ($WaitHours, $TuneStartWaitHours, $TuneWaitMin, $LoadBudget),
# по истечении она пишет строку и выходит с кодом 2 - молча, без стадии и без данных. Когда
# очередь ставится спать на часы (подбор q4km + лесёнки + llama-нога), потолок надо мерить,
# а не предполагать.
#
#   powershell -File queue_deadline_probe_2026-11-16.ps1
#   powershell -File queue_deadline_probe_2026-11-16.ps1 -ReserveMinutes 600
#
# Коды: 0 - всем живым очередям хватает потолка, 1 - у кого-то срок раньше оценки конца
# загрузки стенда, 2 - зонд не состоялся (ни одного живого планировщика или нет файлов).
param(
    [int]$ReserveMinutes = 540,
    [string]$ScriptsDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$now = Get-Date

$files = @(Get-ChildItem -LiteralPath $ScriptsDir -Filter "queue_*_2026-11-16.ps1" -File |
           Where-Object { $_.Name -notmatch "stop_all|stop_ladder|stop_after|deadline_probe" })
if ($files.Count -eq 0) {
    Write-Output "ЗОНД НЕ СОСТОЯЛСЯ: в $ScriptsDir нет файлов очередей"; exit 2
}

$procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
          Where-Object { $_.Name -match "powershell" -and $_.CommandLine -match "queue_" })
if ($procs.Count -eq 0) { Write-Output "ЗОНД НЕ СОСТОЯЛСЯ: список процессов пуст"; exit 2 }

# Потолки ожидания вытаскиваются из объявления параметров, а не из памяти о дефолтах.
$propRe = '\[int\]\$(?<name>WaitHours|TuneStartWaitHours|TuneWaitMin|WaitMin)\s*=\s*(?<val>\d+)'
$estEnd = $now.AddMinutes($ReserveMinutes)
$bad = 0
$rows = [System.Collections.Generic.List[object]]::new()

foreach ($f in $files) {
    $hit = @($procs | Where-Object { $_.CommandLine -match [regex]::Escape($f.Name) })
    if ($hit.Count -eq 0) { continue }
    $text = Get-Content -LiteralPath $f.FullName -Encoding UTF8 -Raw
    $caps = @([regex]::Matches($text, $propRe))
    $hours = @()
    foreach ($c in $caps) {
        $v = [int]$c.Groups["val"].Value
        if ($c.Groups["name"].Value -match "Min$") { $hours += ($v / 60.0) } else { $hours += $v }
    }
    # Потолка нет - не «0 ч», а «ждёт сколько потребуется»: такие очереди проверять на
    # истечение бессмысленно, иначе мера краснеет на вечном ожидании.
    $noCeiling = ($hours.Count -eq 0)
    if ($noCeiling) { $hours = @(99999.0) }
    # Минимальный потолок - худший случай: цикл с несколькими ожиданиями (лесёнка по семействам).
    $minH = ($hours | Measure-Object -Minimum).Minimum
    $start = ($hit | Sort-Object CreationDate | Select-Object -First 1).CreationDate
    $deadline = $start.AddHours($minH)
    $rows.Add([pscustomobject]@{
        Name = $f.Name; Pid = $hit[0].ProcessId; Start = $start.ToString("HH:mm:ss")
        CeilingH = [math]::Round($minH, 1); Deadline = $deadline.ToString("HH:mm:ss")
        Ok = ($deadline -ge $estEnd)
    })
    if ($deadline -lt $estEnd) { $bad++ }
}

if ($rows.Count -eq 0) { Write-Output "ЗОНД НЕ СОСТОЯЛСЯ: живых очередей не найдено (0 строк)"; exit 2 }

Write-Output ("оценка конца загрузки стенда: {0} (резерв {1} мин от {2})" -f `
              $estEnd.ToString("HH:mm:ss"), $ReserveMinutes, $now.ToString("HH:mm:ss"))
foreach ($r in $rows) {
    Write-Output ("  {0,-34} pid {1,-6} старт {2}  потолок {3,5} ч  истекает {4}  {5}" -f `
                  $r.Name, $r.Pid, $r.Start, $r.CeilingH, $r.Deadline,
                  $(if ($r.Ok) { "хватает" } else { "НЕ ХВАТАЕТ" }))
}
$m = @($procs | Where-Object { $_.CommandLine -match "queue_tune_llama|queue_tune_strata|queue_ladder|queue_iq4xs|queue_needles|queue_code_grid" }).Count
Write-Output ("живых планировщиков очередей: {0}, проверено с потолком: {1}, не хватает: {2}" -f $m, $rows.Count, $bad)
if ($bad -gt 0) { exit 1 }
exit 0
