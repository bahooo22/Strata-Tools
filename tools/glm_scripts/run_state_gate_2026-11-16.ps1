# Состояние живого прогона сетки 16.11: прогресс, живость движка, вытеснение страниц.
# Локали-независимые счётчики берутся из классов Win32_PerfFormattedData_* (имена свойств ASCII).
# Запуск: powershell -NoProfile -ExecutionPolicy Bypass -File run_state_gate_2026-11-16.ps1 [-Samples 3]
param([int]$Samples = 3, [int]$DelaySec = 3)

$GB = 1GB
$LOG = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\grid16-missing-2026-11-16.log'
$ART = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\grid16-2026-11-16.jsonl'

Write-Output ("now={0}" -f (Get-Date -Format 'HH:mm:ss'))

if (Test-Path $LOG) {
  $li = Get-Item $LOG
  Write-Output ("log_mtime={0}  age_sec={1}" -f $li.LastWriteTime.ToString('HH:mm:ss'), [int]((Get-Date) - $li.LastWriteTime).TotalSeconds)
  $heads = Select-String -Path $LOG -Pattern '^=== ' | Select-Object -Last 3
  foreach ($h in $heads) { Write-Output ("head: " + $h.Line) }
  $tail = Get-Content $LOG -Tail 6
  foreach ($t in $tail) { if ($t.Trim()) { Write-Output ("tail: " + $t) } }
} else { Write-Output "log: НЕТ ФАЙЛА" }

$recs = @(Get-Content $ART | Where-Object { $_.Trim() } | ForEach-Object { try { $_ | ConvertFrom-Json } catch { $null } })
Write-Output ("artefact_records={0}" -f $recs.Count)
# Поля записи артефакта: family / leg / window (не fam / win).
$keys = $recs | Where-Object { -not $_.rc } | ForEach-Object { "$($_.family)/$($_.leg)/$($_.window)" } | Sort-Object -Unique
Write-Output ("cells_with_measure={0}" -f $keys.Count)
foreach ($r in ($recs | Select-Object -Last 3)) {
  Write-Output ("rec {0}/{1}/{2} rc={3} pp={4} tg={5} sec={6} stamp={7}" -f `
    $r.family, $r.leg, $r.window, $r.rc, $r.pp, $r.tg, $r.seconds, $r.stamp)
}

# Процессы двух ног + python-носитель.
$procs = Get-Process -Name 'llama-server', 'strata-q36', 'python' -ErrorAction SilentlyContinue
foreach ($p in $procs) {
  Write-Output ("proc {0} pid={1} ws_gib={2:N2} cpu_sec={3:N0} start={4:HH:mm:ss}" -f `
    $p.ProcessName, $p.Id, ($p.WorkingSet64 / $GB), $p.CPU, $p.StartTime)
}
if (-not $procs) { Write-Output "proc: нет ни одного процесса ноги/носителя" }

$perf = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
Write-Output ("avail_mbytes={0}  pages_per_sec={1}  cache_mbytes={2}" -f `
  $perf.AvailableMBytes, $perf.PagesPerSec, $perf.CacheBytes)

foreach ($x in @(Get-CimInstance Win32_Process -Filter "Name='llama-server.exe' OR Name='strata_q36.exe' OR Name='strata-q36.exe' OR Name='python.exe' OR Name='python3.exe'")) {
  $cl = $x.CommandLine
  if ($cl -notmatch 'grid16|llama-server|strata') { continue }
  $keep = ($cl -replace '.*--model\s+', 'model=') -replace '\s+--', "`n  --"
  Write-Output ("cmdline pid={0}" -f $x.ProcessId)
  ($keep -split "`n" | Select-Object -First 14) | ForEach-Object { Write-Output ("   " + $_.Trim()) }
}

for ($i = 1; $i -le $Samples; $i++) {
  $pp = @(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process |
    Where-Object { $_.Name -match 'llama-server|strata-q36|strata_q36' })
  if (-not $pp) { Write-Output "sample${i}: движок не запущен"; break }
  foreach ($x in $pp) {
    Write-Output ("sample{0} {1} pid={2} ws_mib={3:N0} pagefaults_per_sec={4:N0} read_bytes_per_sec={5:N0}" -f `
      $i, $x.Name, $x.IDProcess, ($x.WorkingSet / 1MB), $x.PageFaultsPerSec, $x.IOReadBytesPerSec)
  }
  if ($i -lt $Samples) { Start-Sleep -Seconds $DelaySec }
}

# Версия кода в живом процессе: если mtime носителя позже старта python, процесс работает
# на прежнем коде (модуль загружен в память) и его strata-нога huihui повторит rc=1.
$PY = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\grid16_run_2026-11-16.py'
$carrier = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'grid16_run' })
foreach ($c in $carrier) {
  $st = $c.CreationDate
  $mt = (Get-Item $PY).LastWriteTime
  $has_fix = Select-String -Path $PY -Pattern 'def tokenizer_diff' -Quiet
  Write-Output ("carrier pid={0} start={1:HH:mm:ss}  py_mtime={2:HH:mm:ss}  fix_in_file={3}  process_on_old_code={4}" -f `
    $c.ProcessId, $st, $mt, $has_fix, ($mt -gt $st))
}
if (-not $carrier) { Write-Output "carrier: процесс-носитель grid16_run не найден (прогон завершён)" }

$os = Get-CimInstance Win32_OperatingSystem
Write-Output ("ram_total_gib={0:N1} ram_free_gib={1:N1}" -f ($os.TotalVisibleMemorySize / 1MB), ($os.FreePhysicalMemory / 1MB))

$rc = $LASTEXITCODE
Write-Output ("state_gate_rc={0}" -f $(if ($null -eq $rc) { 0 } else { $rc }))
