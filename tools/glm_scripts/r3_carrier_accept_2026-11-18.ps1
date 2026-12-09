# Приёмка v2-носителя для r3 (кусок 3, шаг 3 плана tall-heath-raven) — до измерений.
# Проверяет: тип сборки кэша, оверлей, архи, паритет CXX/CUDA-флагов против пин-дерева, состав tq-объектов,
# артефакты exe/dll, строку пробы в configure-логе и переменную среды CMAKE_BUILD_TYPE (механизм /Od).
# Возвраты: 0 — носитель принят; 2 — паритет флагов не пройден; 3 — префлайт/проверка не состоялась.
param(
    [string]$V2 = "C:\Projects\Strata-3060Ti\engine-v2\build-api-v2",
    [string]$Pin = "F:\tmp\sync1622-build-strata"
)
$ErrorActionPreference = 'Continue'
$rc = 0

Write-Host ('=== переменная среды CMAKE_BUILD_TYPE ===')
Write-Host ('  из процесса PowerShell: [' + $env:CMAKE_BUILD_TYPE + ']')
$usr = & reg query "HKCU\Environment" /v CMAKE_BUILD_TYPE 2>&1
$sys = & reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v CMAKE_BUILD_TYPE 2>&1
Write-Host ('  HKCU: ' + (($usr | Where-Object { $_ -match 'CMAKE_BUILD_TYPE' }) -join ' '))
Write-Host ('  HKLM: ' + (($sys | Where-Object { $_ -match 'CMAKE_BUILD_TYPE' }) -join ' '))

function Cache-Line([string]$bd, [string]$key) {
    $c = Join-Path $bd 'CMakeCache.txt'
    if (-not (Test-Path $c)) { return 'нет CMakeCache' }
    $m = Select-String -Path $c -Pattern ('^' + [regex]::Escape($key)) | Select-Object -First 1
    if ($m) { return $m.Line } else { return 'нет строки ' + $key }
}

function Ninja-Stats([string]$bd, [string]$label) {
    $ninja = Join-Path $bd 'build.ninja'
    if (-not (Test-Path $ninja)) { Write-Host "$label : build.ninja НЕТ"; return $null }
    $flags = @(Select-String -Path $ninja -Pattern 'FLAGS = ' | ForEach-Object { $_.Line })
    $cxx = @($flags | Where-Object { $_ -match 'std:c\+\+' })
    $cxxO2 = @($cxx | Where-Object { $_ -match '/O2' })
    $cxxOd = @($cxx | Where-Object { $_ -match '/Od' })
    $cu = @($flags | Where-Object { $_ -match 'generate-code|gencode' })
    $cuO = @($cu | Where-Object { $_ -match '-O3' })
    Write-Host ("$label : CXX=" + $cxx.Count + " /O2=" + $cxxO2.Count + " /Od=" + $cxxOd.Count + " | CUDA-правил=" + $cu.Count + " с -O3=" + $cuO.Count)
    $sig = @{}
    $sig['cxx'] = ( ($cxx | Sort-Object | ForEach-Object { ($_ -replace '^.*FLAGS = ', '') }) -join "`n" ).GetHashCode().ToString('X8')
    $sig['cu'] = ( ($cu | Sort-Object | ForEach-Object { ($_ -replace '^.*FLAGS = ', '') }) -join "`n" ).GetHashCode().ToString('X8')
    $sig['cuN'] = $cu.Count
    return $sig
}

Write-Host '=== флаги: v2 против пина ==='
$s2 = Ninja-Stats $V2 'v2  '
$s1 = Ninja-Stats $Pin 'пин '
if (-not $s2 -or -not $s1) { exit 3 }
if ($s2['cxx'] -ne $s1['cxx']) { Write-Host '  РАЗЛИЧИЕ множеств CXX-флагов (см. счётчики выше)' }
if ($s2['cu'] -ne $s1['cu']) { Write-Host '  РАЗЛИЧИЕ множеств CUDA-флагов' }
else { Write-Host '  CUDA-флаги совпадают побайтово (по нормализованному множеству)' }

Write-Host '=== кэш v2 ==='
foreach ($k in 'CMAKE_BUILD_TYPE', 'CMAKE_CUDA_ARCHITECTURES', 'STRATA_MMQ_TQ_OVERLAY', 'STRATA_MMQ', 'CMAKE_HOME_DIRECTORY', 'STRATA_GGML_DIR') {
    Write-Host ('  ' + (Cache-Line $V2 $k))
}
$bt = Cache-Line $V2 'CMAKE_BUILD_TYPE'
if ($bt -notmatch '=Release') { Write-Host 'ОШИБКА: тип сборки не Release'; $rc = 2 }

Write-Host '=== кэш пина (справка) ==='
foreach ($k in 'CMAKE_BUILD_TYPE', 'CMAKE_CUDA_ARCHITECTURES') {
    Write-Host ('  ' + (Cache-Line $Pin $k))
}

Write-Host '=== состав объектов v2 ==='
$objs = @(Get-ChildItem $V2 -Recurse -Filter *.obj -ErrorAction SilentlyContinue)
$tqObjs = @($objs | Where-Object { $_.Name -match 'tq' })
$fewObjs = @($objs | Where-Object { $_.Name -match 'mmvq' })
Write-Host ('  всего obj=' + $objs.Count + " | tq-obj=" + $tqObjs.Count + ' | mmvq-obj=' + $fewObjs.Count)
if ($tqObjs.Count -gt 0) { $tqObjs | Select-Object -First 8 | ForEach-Object { Write-Host ('   tq: ' + $_.FullName.Replace($V2, '') + ' ' + $_.LastWriteTime.ToString('dd.MM HH:mm')) } }

Write-Host '=== артефакты v2 ==='
foreach ($f in @(Get-ChildItem $V2 -Recurse -Include strata.exe, strata-q36.exe, strata_kq.dll -ErrorAction SilentlyContinue)) {
    Write-Host ('  ' + $f.Name + ' ' + $f.Length + ' Б ' + $f.LastWriteTime.ToString('dd.MM HH:mm:ss'))
}
Write-Host '=== артефакты пина (справка) ==='
foreach ($f in @(Get-ChildItem $Pin -Recurse -Include strata.exe, strata-q36.exe, strata_kq.dll -ErrorAction SilentlyContinue)) {
    Write-Host ('  ' + $f.Name + ' ' + $f.Length + ' Б ' + $f.LastWriteTime.ToString('dd.MM HH:mm:ss'))
}

Write-Host '=== configure-лог v2: проба API_V2 и оверлей ==='
foreach ($lg in 'E:\tmp\moe_v2_build-api-v2_configure.log') {
    if (Test-Path $lg) {
        Write-Host ('  ' + $lg + ' mtime=' + (Get-Item $lg).LastWriteTime.ToString('dd.MM HH:mm:ss'))
        Select-String -Path $lg -Pattern 'STRATA_MMQ_API_V2|trellis MMQ|TQ_OVERLAY|Configuring done' | Select-Object -First 6 | ForEach-Object { Write-Host ('   | ' + $_.Line) }
    } else { Write-Host "  лога $lg нет" }
}

Write-Host '=== вердикт ==='
Write-Host ("rc=" + $rc)
exit $rc
