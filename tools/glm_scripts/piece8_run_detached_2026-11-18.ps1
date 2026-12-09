# Detached start for the SSD cold/warm pair, so the run does not die with a background Bash task.
#
# Measured 18.11: the background Bash task closed with code 0 but its whole process tree was
# killed - the python carrier and bench_dialog died, while llama-server was orphaned and kept
# holding the GPU and the port for another 20 minutes with an empty journal. Start-Process
# detaches the process from that tree, so liveness is measured by the carriers
# (piece8b_watch_2026-11-18.py), never by the task notification.
#
# This file is ASCII-only on purpose: Windows PowerShell 5 decodes a BOM-less UTF-8 script as
# cp1251, and the resulting mojibake breaks the parser (that is exactly the failure seen 18.11).
# The Write tool strips a BOM, so transliteration is not an option here.
#
# Run: powershell -NoProfile -ExecutionPolicy Bypass -File piece8_run_detached_2026-11-18.ps1

$ErrorActionPreference = 'Stop'

$Py = 'C:\Program Files\Python314\python.exe'
$Script = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\piece8_ssd_coldwarm_2026-11-18.py'
$Out = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session\piece8-ssd-coldwarm.txt'
$BusyNames = @('llama-server', 'strata-q36', 'strata', 'cl', 'link', 'cmake', 'ninja', 'nvcc', 'cicc', 'ptxas')

# Preflight before detaching: a foreign server or an active compilation means do not start at all.
$busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $BusyNames -contains $_.ProcessName })
if ($busy.Count -gt 0) {
    Write-Output 'REFUSED: a stand process is already alive - run not started'
    $busy | ForEach-Object { Write-Output ('  pid=' + $_.Id + ' name=' + $_.ProcessName) }
    exit 4
}
if (Test-Path $Out) { Remove-Item $Out -Force }

# $pid is a reserved PowerShell variable, so the process object cannot be named that.
$proc = Start-Process -FilePath $Py -ArgumentList @('-X', 'utf8', '-u', $Script, '--run') `
    -RedirectStandardOutput $Out -WindowStyle Hidden -PassThru
Write-Output ('detached run started: pid=' + $proc.Id)
Write-Output ('output file exists: ' + (Test-Path $Out))
exit 0
