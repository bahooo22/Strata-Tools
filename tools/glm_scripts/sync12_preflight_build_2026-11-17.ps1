# sync12: префлайт сборки комплекта (engine main + llama kit-all-sync) носитель
# packaging/kit/ci/build_kit.ps1. Только чтение: куст уже содержит worktree kit-all-sync
# (llama-kit), новых каталогов и worktree скрипт не создаёт.
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Llama  = 'C:\Projects\Strata-3060Ti\llama-master',
    [string] $StrataBuild = 'C:\Projects\Strata-3060Ti\engine\build-kit-portable'
)

function Sec([string]$T) { Write-Output ""; Write-Output "###### $T ######" }
function CacheVal([string]$Dir, [string]$Key) {
    $f = Join-Path $Dir 'CMakeCache.txt'
    if (-not (Test-Path $f)) { return "<нет $f>" }
    $l = Select-String -Path $f -Pattern ('^{0}:[^=]*=(.*)$' -f [regex]::Escape($Key)) | Select-Object -First 1
    if (-not $l) { return '<строки нет>' }
    return $l.Matches[0].Groups[1].Value.Trim()
}

Sec '1. кэш существующей сборки Страты (чтобы не сломать Assert-CudaGraph)'
foreach ($k in @('CMAKE_HOME_DIRECTORY','CMAKE_BUILD_TYPE','CMAKE_CUDA_COMPILER','CMAKE_CUDA_ARCHITECTURES',
                 'STRATA_ENABLE_CUDA','STRATA_MMQ','STRATA_PORTABLE','STRATA_GGML_DIR','CMAKE_MAKE_PROGRAM','CMAKE_CXX_COMPILER')) {
    Write-Output ("  {0,-26} = {1}" -f $k, (CacheVal $StrataBuild $k))
}
$exe = Join-Path $StrataBuild 'strata-q36.exe'
if (Test-Path $exe) { $i = Get-Item $exe; Write-Output ("  exe: {0} Б, {1}" -f $i.Length, $i.LastWriteTime.ToString('dd.MM HH:mm:ss')) } else { Write-Output '  exe в этом каталоге нет' }

Sec '2. тулчейн'
$nvccCache = (CacheVal $StrataBuild 'CMAKE_CUDA_COMPILER').Replace('\','/')
$cudaFromCache = if ($nvccCache -match '^(.*)/bin/nvcc\.exe$') { $matches[1] } else { '' }
Write-Output "  CUDA из кэша: '$cudaFromCache'  (корень существует: $([bool]($cudaFromCache -and (Test-Path $cudaFromCache))))"
foreach ($t in @('nvcc.exe','cuobjdump.exe')) {
    $p = if ($cudaFromCache) { "$cudaFromCache/bin/$t" } else { '' }
    Write-Output "  $t -> $([bool]($p -and (Test-Path $p))) $p"
}
foreach ($t in @('cmake.exe','ninja.exe','python.exe')) {
    $p = Join-Path $Engine ".venv\Scripts\$t"
    Write-Output "  .venv $t -> $([bool](Test-Path $p))"
}
$vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
Write-Output "  vswhere: $([bool](Test-Path $vswhere))"
if (Test-Path $vswhere) {
    $v = & $vswhere -latest -products * -requires Microsoft.VisualCpp.Tools.Host.x64 -property installationPath 2>&1
    Write-Output "  VS с VC++: $v"
    foreach ($line in @($v)) { if ($line) { Write-Output "      vcvars64: $([bool](Test-Path (Join-Path $line 'VC\Auxiliary\Build\vcvars64.bat')))" } }
}

Sec '3. куст: существующие worktree, их головы, чистота и каталоги сборки (новых не заводить)'
$o = & git -C $Llama worktree list --porcelain 2>&1
Write-Output "  rc=$LASTEXITCODE worktree list (llama):"
(@($o -split "`n" | Where-Object { $_ -match '^(worktree|branch)' })) | ForEach-Object { "      $_" }
$kit = 'C:\Projects\Strata-3060Ti\llama-kit'
foreach ($t in @(@('llama-master','master'), @('llama-kit','kit-all-sync'), @('llama.cpp','bench-3060ti'))) {
    $p = "C:\Projects\Strata-3060Ti\$($t[0])"
    if (-not (Test-Path $p)) { Write-Output "  $($t[0]): каталога нет"; continue }
    $h = & git -C $p rev-parse --abbrev-ref HEAD 2>&1
    $s = & git -C $p rev-parse --short HEAD 2>&1
    $d = & git -C $p status --porcelain 2>&1
    $dn = @($d | Where-Object { "$_".Trim() -ne '' }).Count
    $bd = Join-Path $p 'build-kit'
    $objs = 0; $home_ = '<нет кэша>'
    if (Test-Path (Join-Path $bd 'CMakeCache.txt')) {
        $home_ = CacheVal $bd 'CMAKE_HOME_DIRECTORY'
        $objs = @(Get-ChildItem -LiteralPath $bd -Recurse -File -Include *.obj, *.o -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '[\\/][^\\/]+\.dir[\\/]' }).Count
    }
    $hostWt = CacheVal $bd 'CMAKE_CUDA_ARCHITECTURES'
    Write-Output ("  {0,-13} HEAD {1} ({2}) грязных {3} | build-kit: home='{4}' объектов {5} арх='{6}'" -f `
        $t[0], $s, $h, $dn, $home_, $objs, $hostWt)
}
Write-Output "  ожидаемые головы: master=13a3b80c7 kit-all-sync=c5645b4a6"

Sec '3b. выходы Страты и каталог мер комплекта'
$dll = @(Get-ChildItem -LiteralPath $StrataBuild -Filter '*.dll' -ErrorAction SilentlyContinue)
Write-Output "  $StrataBuild : dll $($dll.Count)"
foreach ($f in @($dll | Where-Object { $_.Name -match 'strata|ggml|llama' })) {
    Write-Output ("      {0,-26} {1,11} Б  {2}" -f $f.Name, $f.Length, $f.LastWriteTime.ToString('dd.MM HH:mm'))
}
foreach ($n in @('strata-q36.exe','strata.exe')) {
    $f = Join-Path $StrataBuild $n
    if (Test-Path $f) { $i = Get-Item $f; Write-Output ("      {0,-26} {1,11} Б  {2}" -f $n, $i.Length, $i.LastWriteTime.ToString('dd.MM HH:mm')) }
    else { Write-Output "      $n : нет" }
}
foreach ($d in @('C:\Projects\Strata-3060Ti\dist', 'C:\Projects\Strata-3060Ti\engine\dist')) {
    Write-Output "  каталог мер '$d' : $([bool](Test-Path $d))"
}
$busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(cl|link|nvcc|cicc|ninja|cmake)$' })
Write-Output "  идущая компиляция (cl/link/nvcc/cicc/ninja/cmake): $($busy.Count) процессов $(($busy | Group-Object ProcessName | ForEach-Object { "$($_.Name)x$($_.Count)" }) -join ' ')"
$py = @(Get-Process python -ErrorAction SilentlyContinue | Select-Object -First 4)
foreach ($q in $py) { Write-Output "      python PID $($q.Id) RAM $([math]::Round($q.WorkingSet64/1MB)) МБ" }

Sec '4. как носитель сборки сам себя проверяет'
$o = & pwsh -NoProfile -File (Join-Path $Engine 'packaging/kit/ci/build_kit.ps1') -SelfTest 2>&1
$rc = $LASTEXITCODE
$tail = @($o -split "`n" | Where-Object { "$_".Trim() -ne '' })
Write-Output "  build_kit.ps1 -SelfTest : rc=$rc ; строк вывода $($tail.Count)"
$tail | Where-Object { $_ -match 'ОТКАЗ|ПРОВАЛ|bad|ИТОГ|OK|не ' } | Select-Object -First 12 | ForEach-Object { "      $($_.Trim())" }
