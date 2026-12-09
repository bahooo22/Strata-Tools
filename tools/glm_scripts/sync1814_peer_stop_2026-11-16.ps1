#requires -Version 7
<#
    sync1814_peer_stop_2026-11-16.ps1 - остановка остатков съёмочной зоны напарницы
    (её llama-server + пять queue-носителей, названных замером 15:26).
    Цель - очистить машину для шага 2 синка по указанию пользователя 12:25Z.
    Правила: сначала -DryRun с полным списком (pid, имя, RAM, время жизни, признак живости
    по процессорному времени); поражаются ТОЛЬКО процессы из фиксированного списка имён
    носителей и дерево движка llama-server из F:\tmp\sync1622-build-llama.
    Носители синка (sync16*), harness и чужие редакторы не трогаются.
#>
param([switch]$DryRun)
$queueNames = @(
    'queue_needles_rest_2026-11-16.ps1', 'queue_tune_llama_2026-11-16.ps1',
    'queue_tune_strata_rest_2026-11-16.ps1', 'queue_code_grid_2026-11-16.ps1',
    'queue_llama_backfill_2026-11-16.ps1'
)
$pat = ($queueNames -join '|')
$q = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match $pat -and $_.Name -match 'powershell|pwsh' })
$eng = @(Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -match '^(llama-server|strata-q36)\.exe$' -and $_.CommandLine -match 'sync1622-build-llama|serve.server') -or
    ($_.Name -eq 'python.exe' -and $_.CommandLine -match 'serve.server') })
# дерево движка: потомки (няня сервера - serve.server python)
$targets = New-Object System.Collections.Generic.List[object]
foreach ($p in ($q + $eng)) {
    $targets.Add($p)
    $seen = @{}
    $stack = New-Object System.Collections.Generic.Stack[object]
    $stack.Push($p)
    $seen[$p.ProcessId] = $true
    while ($stack.Count -gt 0) {
        $cur = $stack.Pop()
        foreach ($ch in @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($cur.ProcessId)")) {
            if (-not $seen.ContainsKey($ch.ProcessId)) { $seen[$ch.ProcessId] = $true; $targets.Add($ch); $stack.Push($ch) }
        }
    }
}
$uniq = @($targets | Group-Object ProcessId | ForEach-Object { $_.Group[0] })
"целей: $($uniq.Count) (носителей очередей $($q.Count), движков $($eng.Count), потомки включены)"
$ramSum = 0
foreach ($p in $uniq) {
    $ws = [math]::Round($p.WorkingSetSize / 1MB, 0)
    $cpuSec = if ($p.UserModeTime) { [math]::Round($p.UserModeTime / 1e7, 1) } else { 0 }
    $ramSum += $ws
    $cl = if ($p.CommandLine) { $p.CommandLine.Substring(0, [Math]::Min(120, $p.CommandLine.Length)) } else { '' }
    ("  pid {0,-6} {1,-18} RAM {2,6} MiB  cpu {3,8} c  старт {4}  {5}" -f $p.ProcessId, $p.Name, $ws, $cpuSec, $p.CreationDate, $cl)
}
"суммарно RAM целей: $ramSum MiB"
if ($DryRun) { "`nDryRun: остановка НЕ выполнена"; exit 0 }
foreach ($p in ($uniq | Sort-Object { 1 }) ) { } # порядок не важен: дети снимаем первыми
foreach ($p in (@($uniq | Where-Object { $_.Name -notmatch 'powershell|pwsh' }) + @($uniq | Where-Object { $_.Name -match 'powershell|pwsh' }))) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction Continue
}
Start-Sleep -Seconds 3
$after = @(Get-CimInstance Win32_Process | Where-Object {
    ($_.CommandLine -match $pat -and $_.Name -match 'powershell|pwsh') -or
    ($_.Name -match '^(llama-server|strata-q36)\.exe$' -and $_.CommandLine -match 'sync1622-build-llama') })
"остаток после остановки: $($after.Count)"
if ($after.Count -gt 0) { $after | ForEach-Object { "  pid $($_.ProcessId) $($_.Name)" }; exit 1 }
"ИТОГ: остатки съёмочной зоны сняты"
