<#
    Досъёмка конфликта 14:58: полные командные строки и родители для живых python-носителей,
    плюс вердикт, какая очередь (pid планировщика) их породила. Только читает.
    Вызов: powershell -NoProfile -ExecutionPolicy Bypass -File dump_conflict_2026-11-16.ps1
#>
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$out = "E:\tmp\conflict_1116.txt"
$lines = [System.Collections.Generic.List[string]]::new()

$all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -in @("python.exe", "strata-q36.exe", "strata.exe", "llama-server.exe", "powershell.exe", "pwsh.exe") })
$byPid = @{}
foreach ($p in $all) { $byPid[[int]$p.ProcessId] = $p }

$lines.Add("снимок на $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))  (всего процессов затронуто: $($all.Count))")
$lines.Add("")
$lines.Add("=== python / движки: полная командная строка + родитель ===")
foreach ($p in ($all | Where-Object { $_.Name -in @("python.exe", "strata-q36.exe", "strata.exe", "llama-server.exe") } |
                 Sort-Object CreationDate)) {
    $par = $byPid[[int]$p.ParentProcessId]
    $parName = if ($par) { "$($par.Name):$($par.ProcessId)" } else { "нет (родитель умер)" }
    $cl = [string]$p.CommandLine
    if ($cl.Length -gt 420) { $cl = $cl.Substring(0, 420) + " ..." }
    $lines.Add("")
    $lines.Add(("pid={0} {1} старт {2}" -f $p.ProcessId, $p.Name, $p.CreationDate.ToString('HH:mm:ss')))
    $lines.Add(("  родитель: {0}" -f $parName))
    $lines.Add(("  cmd: {0}" -f $cl))
    if ($par) {
        $pcl = [string]$par.CommandLine
        if ($pcl.Length -gt 260) { $pcl = $pcl.Substring(0, 260) + " ..." }
        $lines.Add(("  род.cmd: {0}" -f $pcl))
    }
    $mem = [int](Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue | Select-Object -Expand WorkingSet64) / 1GB
    $lines.Add(("  рабочая набор {0:N2} ГиБ" -f $mem))
}

$lines.Add("")
$lines.Add("=== планировщики очередей (powershell) и их стадия ожидания ===")
foreach ($p in ($all | Where-Object { $_.Name -in @("powershell.exe", "pwsh.exe") } | Sort-Object CreationDate)) {
    $cl = [string]$p.CommandLine
    if ($cl -notlike "*glm*scripts*") { continue }
    if ($cl.Length -gt 220) { $cl = $cl.Substring(0, 220) + " ..." }
    $lines.Add(("  pid={0} старт {1} дети={2}  {3}" -f $p.ProcessId, $p.CreationDate.ToString('HH:mm:ss'),
                @($all | Where-Object { $_.ParentProcessId -eq $p.ProcessId }).Count, $cl))
}
[IO.File]::WriteAllLines($out, $lines, (New-Object Text.UTF8Encoding $true))
Write-Host "записано: $out"
