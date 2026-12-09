#requires -Version 7
# Называет поимённо процессы, из-за которых префлайт sync1810 красный.
# Различает: мои остатки (glm/scripts, sync16*/kit502) и чужие живые прогоны.
$eng = @(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^(strata-q36|strata|llama-server)\.exe$' -or $_.CommandLine -match 'serve\.server' })
"=== движки/серверы: $($eng.Count) ==="
foreach ($p in $eng) {
    $cl = if ($p.CommandLine) { $p.CommandLine.Substring(0, [Math]::Min(180, $p.CommandLine.Length)) } else { '(нет доступа)' }
    "  pid $($p.ProcessId) $($p.Name) старт $($p.CreationDate)";  "    $cl"
}
$car = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'sync1636|kit502|queue_|ladder' })
"=== носители очередей/синка: $($car.Count) ==="
foreach ($p in $car) {
    $cl = if ($p.CommandLine) { $p.CommandLine.Substring(0, [Math]::Min(200, $p.CommandLine.Length)) } else { '(нет доступа)' }
    $mine = if ($p.CommandLine -match 'sync1636|kit502') { 'МОИ' } else { 'чужой/нейтральный' }
    "  [$mine] pid $($p.ProcessId) $($p.Name) старт $($p.CreationDate)";  "    $cl"
}
