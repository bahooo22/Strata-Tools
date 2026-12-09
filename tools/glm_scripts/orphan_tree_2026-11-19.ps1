# List/stop the orphaned measurement tree. ASCII only: no BOM needed.
# Usage: orphan_tree_2026-11-19.ps1 [-Kill]
param([switch]$Kill)
$ErrorActionPreference = 'Stop'
$targets = @()
$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python\.exe|strata-q36\.exe' }
foreach ($p in $procs) {
    $cl = $p.CommandLine
    if (-not $cl) { $cl = '' }
    if ($cl -match '8186' -or $cl -match 'serve\.server' -or $p.Name -eq 'strata-q36.exe' -or $cl -match 'grid16_run|live_strata|grid16_v2_compare') {
        $targets += $p
        "{0,-8} ppid={1,-8} {2,-18} {3}" -f $p.ProcessId, $p.ParentProcessId, $p.Name, $cl.Substring(0, [Math]::Min(120, $cl.Length))
    }
}
"targetov: {0}" -f $targets.Count
if ($Kill) {
    foreach ($p in $targets) {
        try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; "killed {0} ({1})" -f $p.ProcessId, $p.Name }
        catch { "skip {0}: {1}" -f $p.ProcessId, $_.Exception.Message }
    }
    Start-Sleep -Seconds 3
    $left = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'strata-q36.exe' })
    "posle: strata-q36 = {0}" -f $left.Count
}
