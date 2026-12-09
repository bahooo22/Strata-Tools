# Одноразовый зонд: кто держит стенд сейчас (16.11, вечер).
# Цель — одним прогоном ответить на три вопроса:
#   1) какие планировщики очередей живы и какие из них GPU-съёмки (retry-llama = очередь 4);
#   2) горит ли карта прямо сейчас (strata/llama/serve.server) и на какой модели;
#   3) жив ли подбор heretic-q4km (grid16-best-*.json — его выход).
# Ничего не убиваю и не правлю — только снимок.
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

function Show-Header([string]$t) { Write-Host ""; Write-Host "=== $t ===" }

Show-Header "1. Планировщики очередей (powershell с queue в командной строке)"
$q = Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='pwsh.exe'" |
    Where-Object { $_.CommandLine -match 'queue' }
foreach ($p in $q) {
    $mark = if ($p.CommandLine -match 'retry-llama') { '<== ОЧЕРЕДЬ 4 (llama-добор)' } else { '' }
    Write-Host ("pid {0}  старт {1}  {2}{3}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'), $mark, '')
    Write-Host ("    cmd: " + ($p.CommandLine -replace '\s+', ' ').Substring(0, [Math]::Min(220, $p.CommandLine.Length)))
}
Write-Host ("всего планировщиков с 'queue': {0}" -f @($q).Count)

Show-Header "2. Живые движки/серверы на стенде"
$gpu = Get-CimInstance Win32_Process |
    Where-Object { $_.Name -match 'strata|llama|serve\.server' }
foreach ($p in $gpu) {
    Write-Host ("pid {0}  старт {1}  {2}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'), $p.Name)
    Write-Host ("    cmd: " + ($p.CommandLine -replace '\s+', ' ').Substring(0, [Math]::Min(300, $p.CommandLine.Length)))
}
Write-Host ("живых движков/серверов: {0}" -f @($gpu).Count)

Show-Header "3. Порты стенда"
foreach ($port in 8095, 8082, 8081, 8841, 8842, 8843, 8844) {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen
    if ($c) { Write-Host ("порт {0}: ЗАНЯТ pid {1}" -f $port, ($c | Select-Object -First 1 -Expand OwningProcess)) }
    else { Write-Host ("порт {0}: свободен" -f $port) }
}

Show-Header "4. Времена выходов съёмки/подбора (grid16)"
foreach ($f in Get-ChildItem 'E:\tmp\grid16' -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match 'best|journal|\.jsonl$|\.log$' } |
        Sort-Object LastWriteTime -Descending | Select-Object -First 12) {
    Write-Host ("{0:HH:mm:ss}  {1,10}  {2}" -f $f.LastWriteTime, $f.Length, $f.Name)
}

Show-Header "5. Час снимка"
Write-Host ("локальное время: {0}" -f (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))
