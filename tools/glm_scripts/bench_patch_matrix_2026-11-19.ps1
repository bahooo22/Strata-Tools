param(
  [string]$EngineRoot = 'C:/Projects/Strata-3060Ti/engine/engine',
  [string]$Scripts    = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts',
  [string]$Root       = 'F:/tmp/bench-matrix',
  [string]$Venv       = 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts',
  [string[]]$Variants = @('clean','p2','p2p3','p0p2','p0p2p1'),
  [string]$Pair       = 'IQ4_XS / IQ4_XS',
  [string]$Tokens     = '2048,8192'
)
# Per-patch contribution bench on ONE layer (fast): the bench target only, one build dir per variant.
# P0 (the q36 route) is not visible in a one-layer bench; its contribution is an end-to-end point
# (see accept_accel_0216.ps1 and the RUNBOOK).  Results: F:/tmp/bench-matrix/<variant>-bench.log.
$ErrorActionPreference = 'Stop'
$busy = (netstat -ano | Select-String ':8186\s' | Select-String 'LISTENING')
if ($busy) { Write-Host 'STAND BUSY: port 8186 is listening - refuse'; exit 3 }
$vsbat = 'F:/Program Files/Microsoft Visual Studio/18/Professional/VC/Auxiliary/Build/vcvars64.bat'
if (Test-Path -LiteralPath $vsbat) {
  cmd /c "`"$vsbat`" >nul 2>&1 && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path ('Env:' + $matches[1]) -Value $matches[2] }
  }
}
$cmake = Join-Path $Venv 'cmake.exe'
$ninja = Join-Path $Venv 'ninja.exe'
$env:PATH = $Venv + ';' + $env:PATH
$py    = Join-Path $Venv 'python.exe'
$files = @('src/qwen35/q36_engine.cu','src/prefill/moe_fused_iq.cu','src/kernels/cuda/i8_expert.cuh','tests/cuda/prefill_expert_paths_bench.cpp')
New-Item -ItemType Directory -Force -Path $Root | Out-Null

function Reset-Tree {
  Push-Location $EngineRoot
  try { git checkout -- $files } finally { Pop-Location }
}
function Apply-Patches([string[]] $names) {
  foreach ($n in $names) {
    $s = Join-Path $Scripts $n
    & $py -X utf8 $s --apply
    if ($LASTEXITCODE -ne 0) { throw "patch failed: $s" }
  }
}
$map = @{
  'clean'  = @()
  'p2'     = @('apply_0216_prompt_accel_2026-11-19.py')   # P0+P2 in one script: P2's bench effect only (q36 route not in the bench)
  'p2p3'   = @('apply_0216_prompt_accel_2026-11-19.py','apply_0216_q4nl_gu_2026-11-19.py')
  'p0p2'   = @('apply_0216_prompt_accel_2026-11-19.py')
  'p0p2p1' = @('apply_0216_prompt_accel_2026-11-19.py','apply_0216_i8_route_2026-11-19.py')
}
Push-Location $EngineRoot
try { git switch main | Out-Null } finally { Pop-Location }
$bld = Join-Path $Root 'build'
& $cmake -S $EngineRoot -B $bld -G Ninja "-DCMAKE_MAKE_PROGRAM=$ninja" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_ENABLE_SYCL=OFF -DSTRATA_PORTABLE=ON -DSTRATA_BUILD_SPLIT=OFF -DSTRATA_GEOMETRY=flash_next -DSTRATA_BUILD_TESTS=ON -DGgmlDir=C:/Projects/Strata-3060Ti/llama.cpp | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host 'configure FAILED'; exit 1 }
foreach ($v in $Variants) {
  Write-Host "== $v =="
  Reset-Tree
  $patches = $map[$v]
  if ($null -eq $patches) { Write-Host "unknown variant $v"; continue }
  if ($patches.Count -gt 0) { Apply-Patches $patches }
  & $cmake --build $bld --target prefill_expert_paths_bench | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Host "build FAILED $v"; continue }
  $exe = Join-Path $bld 'prefill_expert_paths_bench.exe'
  $log = Join-Path $Root "$v-bench.log"
  & $exe --shape=q36 "--only=$Pair" "--tokens=$Tokens" --i8 --grouped *>&1 | Tee-Object -FilePath $log | Out-Null
  Write-Host "bench log: $log"
}
Reset-Tree
Push-Location $EngineRoot
try { git switch accel/all | Out-Null } finally { Pop-Location }
Write-Host 'matrix done; back on accel/all'
exit 0
