param(
  [string]$NewBuild = 'F:/tmp/accel-0216',
  [string]$PinBuild = 'F:/tmp/sync1622-build-strata',
  [string]$Tag      = 'accel-0216'
)
$ErrorActionPreference = 'Stop'
$py  = 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts/python.exe'
$run = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/grid16_run_2026-11-16.py'
$ver = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/accel_verdict_2026-11-19.py'
$busy = (netstat -ano | Select-String ':8186\s' | Select-String 'LISTENING')
if ($busy) { Write-Host 'STAND BUSY: port 8186 is listening - refuse'; exit 3 }
$env:STRATA_BUILD_DIR = $PinBuild
& $py -X utf8 $run --run kat-iq4xs --legs strata --windows 160k --tune --tune-combos '256|8' --tag ($Tag + '-pin-a')
if ($LASTEXITCODE -ne 0) { exit 1 }
$env:STRATA_BUILD_DIR = $NewBuild
& $py -X utf8 $run --run kat-iq4xs --legs strata --windows 160k --tune --tune-combos '256|8' --tag ($Tag + '-new')
if ($LASTEXITCODE -ne 0) { exit 1 }
$env:STRATA_BUILD_DIR = $PinBuild
& $py -X utf8 $run --run kat-iq4xs --legs strata --windows 160k --tune --tune-combos '256|8' --tag ($Tag + '-pin-b')
if ($LASTEXITCODE -ne 0) { exit 1 }
& $py -X utf8 $ver $Tag
exit $LASTEXITCODE
