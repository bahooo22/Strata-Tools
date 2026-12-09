# Механизм пустых CXX-флагов (кусок 3, шаг 1 плана tall-heath-raven).
# Гипотеза плана: «FLAGS = » в build.ninja пуст, потому что configure прошёл без -DCMAKE_BUILD_TYPE=Release.
# Проверка — два configure в чистые временные деревья с ОДНИМ и тем же списком аргументов, разница ровно
# в наличии -DCMAKE_BUILD_TYPE=Release. Меряется по build.ninja каждого дерева.
# Возвраты: 0 — механизм подтверждён (с Release все CXX-правила с /O2, без Release — ни одного);
# 1 — механизм НЕ подтверждён (оба дерева одинаковы или картина иная) — тогда писать «не установлен»;
# 3 — префлайт не пройден (нет cmake/vcvars/исходника, дерево не сконфигурировалось).
param(
    [string]$Src = "C:\Projects\Strata-3060Ti\engine-v2",
    [string]$GgmlDir = "C:\Projects\Strata-3060Ti\llama.cpp",
    [string]$Root = "E:\tmp\flags-mech-1811"
)
$ErrorActionPreference = 'Continue'

$vs = "f:\Program Files\Microsoft Visual Studio\18\Professional"
$vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
$cmake = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\cmake.exe"
if (-not (Test-Path $vcvars)) { Write-Host "ОТКАЗ: нет $vcvars"; exit 3 }
if (-not (Test-Path $cmake)) { Write-Host "ОТКАЗ: нет $cmake"; exit 3 }
if (-not (Test-Path (Join-Path $Src "CMakeLists.txt"))) { Write-Host "ОТКАЗ: в $Src нет CMakeLists.txt"; exit 3 }

$seen = $false
cmd /c "`"$vcvars`" >nul 2>&1 && set" | ForEach-Object {
    if ($_ -match '^(.*?)=(.*)$') { Set-Item -Path ("env:" + $matches[1]) -Value $matches[2]; $seen = $true }
}
if (-not $seen) { Write-Host "ОТКАЗ: vcvars64 && set не выдал переменных"; exit 3 }
$env:PATH = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts;F:\CUDA\cuda-13.3-kit\bin;" + $env:PATH

function Measure-Ninja([string]$bd, [string]$label) {
    $ninja = Join-Path $bd 'build.ninja'
    if (-not (Test-Path $ninja)) { Write-Host "$label : build.ninja НЕТ — проверка не состоялась"; return $null }
    $rules = @(Select-String -Path $ninja -Pattern 'FLAGS = ' | ForEach-Object { $_.Line } | Where-Object { $_ -match 'std:c\+\+' })
    $o2 = @($rules | Where-Object { $_ -match '/O2' })
    $dbg = @($rules | Where-Object { $_ -match '/Od' })
    $empty = @($rules | Where-Object { $_ -match 'FLAGS = $' -or $_ -match 'FLAGS =\s*$' })
    Write-Host ("$label : CXX-правил=" + $rules.Count + " с /O2=" + $o2.Count + " с /Od=" + $dbg.Count + " пустых FLAGS=" + $empty.Count)
    $cache = Join-Path $bd 'CMakeCache.txt'
    if (Test-Path $cache) {
        foreach ($k in 'CMAKE_BUILD_TYPE', 'CMAKE_CXX_FLAGS', 'CMAKE_CXX_FLAGS_RELEASE') {
            $m = Select-String -Path $cache -Pattern "^$k[:=]" | Select-Object -First 1
            Write-Host ("   кэш " + $(if ($m) { $m.Line } else { $k + ': нет строки' }))
        }
    }
    return @{ total = $rules.Count; o2 = $o2.Count; od = $dbg.Count; empty = $empty.Count }
}

New-Item -ItemType Directory -Force -Path $Root | Out-Null
$base = @(
    "-G", "Ninja",
    "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
    "-DSTRATA_ENABLE_CUDA=ON", "-DSTRATA_MMQ=ON",
    "-DSTRATA_BUILD_TESTS=OFF", "-DSTRATA_PORTABLE=ON",
    "-DCMAKE_CUDA_ARCHITECTURES=86",
    "-DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3-kit\bin\nvcc.exe",
    "-DSTRATA_GGML_DIR=$GgmlDir",
    "-DSTRATA_MMQ_TQ_OVERLAY=OFF"
)
$results = @{}
foreach ($case in 'release', 'notype') {
    $bd = Join-Path $Root $case
    if (Test-Path $bd) { Remove-Item -Recurse -Force $bd }
    $cfgArgs = @("-S", $Src, "-B", $bd) + $base
    if ($case -eq 'release') { $cfgArgs += "-DCMAKE_BUILD_TYPE=Release" }
    $whichCase = if ($case -eq 'release') { 'C -DCMAKE_BUILD_TYPE=Release' } else { 'БЕЗ -DCMAKE_BUILD_TYPE=Release' }
    Write-Host ('=== configure ' + $case + ' (' + $whichCase + ') ===')
    $log = Join-Path $Root ("cfg_" + $case + ".log")
    $out = @(& $cmake @cfgArgs *>&1 | ForEach-Object { "$_" })
    $out | Out-File -FilePath $log -Encoding utf8
    if ($out.Count -eq 0) { Write-Host "ОТКАЗ: configure не выдал ни строки"; exit 3 }
    Write-Host ("   rc=" + $LASTEXITCODE + " строк лога=" + $out.Count)
    if ($LASTEXITCODE -ne 0) { ($out | Select-Object -Last 15) | ForEach-Object { Write-Host ("   | " + $_) }; exit 3 }
    $hit = @($out | Where-Object { $_ -match 'STRATA_MMQ_API_V2 on' }).Count
    Write-Host ("   проба STRATA_MMQ_API_V2 on: " + $hit)
    $results[$case] = Measure-Ninja $bd $case
}

$a = $results['release']; $b = $results['notype']
if (-not $a -or -not $b) { exit 3 }
Write-Host '=== вердикт ==='
$confirmed = ($a.total -gt 0 -and $a.o2 -eq $a.total -and $b.total -gt 0 -and $b.o2 -eq 0)
if ($confirmed) {
    Write-Host ("МЕХАНИЗМ ПОДТВЕРЖДЁН: без -DCMAKE_BUILD_TYPE=Release все " + $b.total + " CXX-правил идут без /O2; с ним — " + $a.o2 + "/" + $a.total)
    exit 0
}
Write-Host ("МЕХАНИЗМ НЕ ПОДТВЕРЖДЁН: release " + $a.o2 + "/" + $a.total + ", notype " + $b.o2 + "/" + $b.total + " — причина пустых флагов в r1/r2 этим прогоном не установлена")
exit 1
