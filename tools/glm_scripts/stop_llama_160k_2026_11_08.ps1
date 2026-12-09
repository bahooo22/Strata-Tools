# Список llama-server/strata-q36 с командными строками; убивает ровно один llama-server с -c 163840.
$ErrorActionPreference = 'Stop'
$srv = @(Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'")
foreach ($p in $srv) { Write-Output ("PID " + $p.ProcessId + " :: " + $p.CommandLine) }
$kill = @($srv | Where-Object { $_.CommandLine -match '-c 163840' })
Write-Output ("[match] " + $kill.Count)
if ($kill.Count -eq 1) {
  Stop-Process -Id $kill[0].ProcessId -Force
  Write-Output ("[kill] " + $kill[0].ProcessId)
} else {
  Write-Output "[skip] refused: need exactly one -c 163840 match"
}
Start-Sleep -Seconds 3
$left = @(Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'")
Write-Output ("[left] llama-server: " + $left.Count)
foreach ($p in $left) { Write-Output ("  still: PID " + $p.ProcessId + " :: " + $p.CommandLine) }
$strata = @(Get-CimInstance Win32_Process -Filter "Name='strata-q36.exe'")
Write-Output ("[strata] strata-q36: " + $strata.Count)
