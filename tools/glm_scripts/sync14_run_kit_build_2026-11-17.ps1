# sync14: запуск штатного носителя build_kit.ps1 на двух ногах в существующих каталогах куста.
# Ничего не плодит: Страта - engine + engine/build-kit-portable, llama - llama-kit (kit-all-sync),
# ggml-дерево - llama.cpp (bench-3060ti), меры - dist/gpu-infer-kit-<tag>.
param(
    [string] $Tag = 'sync1715',
    [switch] $DryRun
)

$Engine = 'C:\Projects\Strata-3060Ti\engine'
$Kit    = 'C:\Projects\Strata-3060Ti\llama-kit'
$Ggml   = 'C:\Projects\Strata-3060Ti\llama.cpp'
$Cuda   = 'F:\CUDA\cuda-13.3'                       # ровно как в CMakeCache сборки Страты
$Vs     = 'F:\Program Files\Microsoft Visual Studio\18\Professional'
$StrataBuild = Join-Path $Engine 'build-kit-portable'
$Out    = "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-$Tag"

Write-Output "=== префлайт: что пойдёт в сборку ==="
foreach ($p in @(@('engine',$Engine), @('llama-kit',$Kit), @('llama.cpp',$Ggml))) {
    $h = & git -C $p[1] rev-parse --short HEAD 2>&1
    $b = & git -C $p[1] rev-parse --abbrev-ref HEAD 2>&1
    $d = & git -C $p[1] status --porcelain 2>&1
    $dl = @($d | Where-Object { "$_".Trim() -ne '' })
    Write-Output ("  {0,-10} {1} на {2}, грязных записей {3}" -f $p[0], $h, $b, $dl.Count)
    $dl | Select-Object -First 8 | ForEach-Object { "      ЧУЖОЕ В ДЕРЕВЕ: $_" }
}
Write-Output "  cuobjdump: $((Get-Command cuobjdump -ErrorAction SilentlyContinue).Source)"
Write-Output "  nvcc: $([bool](Test-Path (Join-Path $Cuda 'bin\nvcc.exe')))  vcvars: $([bool](Test-Path (Join-Path $Vs 'VC\Auxiliary\Build\vcvars64.bat')))"
Write-Output "  кэш Страты: MMQ=$( (Select-String -Path (Join-Path $StrataBuild 'CMakeCache.txt') -Pattern '^STRATA_MMQ:[^=]*=(.*)$' | Select-Object -First 1).Matches[0].Groups[1].Value ) (носитель перезапросит ON)"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
Write-Output "  меры и логи прогона: $Out"
if ($DryRun) { Write-Output '  DryRun: сборка не запущена'; return }

$args2 = @('-NoProfile','-ExecutionPolicy','Bypass','-File',
    (Join-Path $Engine 'packaging\kit\ci\build_kit.ps1'),
    '-StrataSrc', $Engine, '-StrataBuildDir', $StrataBuild,
    '-LlamaSrc', $Kit, '-GgmlDir', $Ggml,
    '-Cuda', $Cuda, '-Vs', $Vs, '-Out', $Out,
    '-Engines', 'strata;llama', '-Arch', '86;89;120')
Write-Output "=== запуск: pwsh File build_kit.ps1 -Engines strata;llama -Arch 86;89;120 ==="
$t0 = Get-Date
$log = Join-Path $Out 'console.log'
& pwsh @args2 *>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Encoding utf8
$rc = $LASTEXITCODE
$sec = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
Write-Output "=== прогон закончен: rc=$rc за $sec с ; лог $log ($((Get-Item $log).Length) Б) ==="
Get-Content -LiteralPath $log -Encoding UTF8 | Select-Object -Last 30 | ForEach-Object { "  | $_" }
