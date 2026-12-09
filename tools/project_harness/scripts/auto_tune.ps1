param(
    [int]$Cores = 0
)
# Picks safe Strata q36 parameters for the VRAM actually free right now.
# Prints a ready-to-use argument line; does not start the engine.
$ErrorActionPreference = "Stop"
$free = [int](nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)
if ($Cores -le 0) { $Cores = [Environment]::ProcessorCount }
$phys = $Cores
try {
    $ci = Get-CimInstance Win32_Processor | Select-Object -First 1
    if ($ci.NumberOfCores) { $phys = [int]$ci.NumberOfCores }
} catch {}

# Measured on the 3060 Ti 8 GB (2026-10-28): after the 4.40 GiB of dense weights
# only ~1.1-1.2 GiB is left, where chunk 256 needs 1143 MiB and fails by 5 MiB;
# chunk 128 fits. Bigger cards keep the larger chunks.
if ($free -lt 9000)       { $ctx = 2048; $chunk = 128; $mtp = 0; $mmq = "auto" }
elseif ($free -lt 12000)  { $ctx = 4096; $chunk = 512; $mtp = 0; $mmq = "on" }
else                      { $ctx = 8192; $chunk = 1024; $mtp = 2; $mmq = "on" }

$workers = [Math]::Max(1, $phys - 1)
$envLine = if ($mmq -eq "off") { "set STRATA_MMQ_KQ=0" } elseif ($mmq -eq "on") { "set STRATA_MMQ_KQ=1" } else { "rem STRATA_MMQ_KQ unset (engine default)" }
Write-Host ("GPU free: {0} MiB" -f $free)
Write-Host ("cores: {0} physical -> the engine picks {1} pool workers; do not pass --cpu-threads" -f $phys, $workers)
Write-Host $envLine
Write-Host ("--max-context {0} --chunk {1} --batch 1 --mtp {2} --no-graph" -f $ctx, $chunk, $mtp)
