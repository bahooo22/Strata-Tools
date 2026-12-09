param(
  [string]$Src  = 'C:/Projects/Strata-3060Ti/engine/engine',
  [string]$Bld  = 'F:/tmp/accel-0216',
  [string]$Ggml = 'C:/Projects/Strata-3060Ti/llama.cpp'
)
$ErrorActionPreference = 'Stop'
$Venv = 'C:/Projects/Strata-3060Ti/engine/.venv/Scripts'
$env:PATH = $Venv + ';' + $env:PATH
$cmake = Join-Path $Venv 'cmake.exe'
$vsbat = 'F:/Program Files/Microsoft Visual Studio/18/Professional/VC/Auxiliary/Build/vcvars64.bat'
if (Test-Path -LiteralPath $vsbat) {
  cmd /c "`"$vsbat`" >nul 2>&1 && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path ('Env:' + $matches[1]) -Value $matches[2] }
  }
  Write-Host "vcvars64 imported"
} else { Write-Host "WARN: vcvars64.bat not found at $vsbat" }
$busy = (netstat -ano | Select-String ':8186\s' | Select-String 'LISTENING')
if ($busy) { Write-Host "STAND BUSY: port 8186 is listening - wait for the running point to finish"; exit 3 }
& $cmake -S $Src -B $Bld -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DSTRATA_ENABLE_SYCL=OFF -DSTRATA_PORTABLE=ON -DSTRATA_BUILD_SPLIT=OFF -DSTRATA_GEOMETRY=flash_next -DSTRATA_BUILD_TESTS=ON -DGgmlDir=$Ggml
if ($LASTEXITCODE -ne 0) { Write-Host "CONFIGURE FAILED rc=$LASTEXITCODE"; exit 1 }
& $cmake --build $Bld --target strata-q36 prefill_expert_paths_bench prefill_fused_q36_test
if ($LASTEXITCODE -ne 0) {
  Write-Host "targeted build failed rc=$LASTEXITCODE - trying all"
  & $cmake --build $Bld
  if ($LASTEXITCODE -ne 0) { Write-Host "BUILD FAILED rc=$LASTEXITCODE"; exit 1 }
}
foreach ($f in @('strata-q36.exe', 'prefill_expert_paths_bench.exe')) {
  $p = Join-Path $Bld $f
  if (-not (Test-Path $p)) { Write-Host "MISSING $p"; exit 1 }
  Write-Host ("OK " + $p + " " + (Get-Item $p).LastWriteTime)
}
Write-Host "BUILD OK: $Bld"
exit 0
