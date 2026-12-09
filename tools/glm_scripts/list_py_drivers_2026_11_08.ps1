# Печатает python-процессы, которые зонд gpu_busy.ps1 считает «драйверами прогонов».
$ErrorActionPreference = 'SilentlyContinue'
$drv = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
       Where-Object { $_.CommandLine -match 'grid_run|grid_llama|llama_grid|live_strata|live_llama|bench_llama|sweep_llama|run-fork-llama|run-stock-llama' }
Write-Output ("[count] " + @($drv).Count)
foreach ($d in $drv) {
  $age = (Get-Date) - $d.CreationDate
  Write-Output ("PID " + $d.ProcessId + " up " + [math]::Round($age.TotalMinutes, 1) + " min :: " + $d.CommandLine)
}
Write-Output "[all python]"
foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'")) {
  Write-Output ("PID " + $p.ProcessId + " :: " + $p.CommandLine)
}
$gpu = @(Get-Process -Name strata-q36, strata, llama-server, llama-cli, llama-bench)
Write-Output ("[engine procs] " + $gpu.Count)
