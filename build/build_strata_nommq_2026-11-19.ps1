<#
  Сборка strata-ноги из слитого дерева 0.2.16 (без MMQ) - носитель 19.11.

  Смысл: пин F:\tmp\sync1622-build-strata собран с MMQ. Чтобы измерить цену MMQ одним прогоном,
  нужна сборка, отличающаяся от пина ТОЛЬКО содержимым слитого дерева. Поэтому конфигурация
  воспроизводит кэш пина: те же компиляторы, ninja, CUDA-архитектуры, CMAKE_BUILD_TYPE и все живые
  опции STRATA_*. Опции, которые апстрим вырезал (3e26b4e15), переносятся в список брошенных и
  печатиются - молча они не исчезают.

  Режимы: preflight | selftest | configure | build | gate | all
  Выход: 0 - собрано и гейты зелёные; 2 - нет носителей/инструментов; 3 - префлайт; 4 - чужой кэш;
         5 - configure; 6 - сборка; 7 - гейт гигиены; 8 - гейт маркеров.
#>
[CmdletBinding()]
param(
    [string] $Src = "C:\Projects\Strata-3060Ti\engine",
    [string] $BuildDir = "F:\tmp\sync1911-build-strata",
    [string] $PinCache = "F:\tmp\sync1622-build-strata\CMakeCache.txt",
    [string] $Log = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-19_session\build-sync1911",
    [string] $Hygiene = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\pin_build_hygiene_2026-11-19.py",
    [ValidateSet("preflight", "selftest", "configure", "build", "gate", "all")] [string] $Mode = "all",
    [int] $Jobs = 4
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version 2.0
$Engine = Join-Path $Src "engine"
$Script:Lines = New-Object System.Collections.Generic.List[string]

function Say([string] $m) {
    $line = "{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $m
    Write-Host $line
    $Script:Lines.Add($line)
}

function Flush-Log([string] $suffix) {
    New-Item -ItemType Directory -Force -Path (Split-Path $Log) | Out-Null
    Set-Content -LiteralPath "$Log-$suffix.log" -Value $Script:Lines -Encoding UTF8
}

# Пути инструментов читаются из кэша пина, чтобы не разошлись с эталонной сборкой.
function Get-PinTool([string] $cacheText, [string] $key) {
    $m = [regex]::Matches($cacheText, "(?m)^$key(?::[A-Z_]+)?=(.+)$")
    if ($m.Count -eq 0) { return "" }
    return $m[0].Groups[1].Value.Trim().Replace("/", "\")
}

# Ключи cmake, живущие в слитом дереве: option(STRATA_X ...) или set(STRATA_X CACHE ...).
# Возврат - hashtable: PowerShell разворачивает список-множество в Object[] и теряет Count/Contains.
function Get-LiveOptionNames([string[]] $cmakeFiles) {
    $live = @{}
    foreach ($f in $cmakeFiles) {
        if (-not (Test-Path -LiteralPath $f)) { continue }
        foreach ($m in [regex]::Matches((Get-Content -LiteralPath $f -Raw), "(?m)^\s*(?:option|set)\(\s*(STRATA_[A-Z0-9_]+)")) {
            $live[$m.Groups[1].Value] = $true
        }
    }
    return $live
}

# Что переносим из кэша пина: BOOL/STRING-опции STRATA_*, живые в новом дереве.
function Get-CarryFlags([string] $cacheText, $live) {
    $carry = New-Object System.Collections.Generic.List[string]
    $dropped = New-Object System.Collections.Generic.List[string]
    $skipName = @("STRATA_GGML_DIR", "STRATA_ORACLE_BUILD_DIR", "STRATA_ORACLE_SOURCE_DIR",
                  "STRATA_PLE_FIXTURE_DIR", "STRATA_GEOMETRY_FILE", "STRATA_ISA_FLOOR")
    foreach ($m in [regex]::Matches($cacheText, "(?m)^(STRATA_[A-Z0-9_]+):(BOOL|STRING|UNINITIALIZED)=(.*)$")) {
        $k = $m.Groups[1].Value
        $v = $m.Groups[3].Value.Trim()
        if ($k -notin $skipName) {
            if ($live.ContainsKey($k)) { $carry.Add("-D$k=$v") } else { $dropped.Add("$k=$v") }
        }
    }
    return [pscustomobject] @{ Carry = $carry; Dropped = $dropped }
}

# Перенесённый build-кэш врёт CMAKE_HOME_DIRECTORY (урок 10.11): чужой кэш - отказ.
function Test-OwnCache([string] $cacheText, [string] $expectedHome) {
    $found = Get-PinTool $cacheText "CMAKE_HOME_DIRECTORY"
    if ($found -eq "") { return "no-home-line" }
    if ($found.TrimEnd("\") -ieq $expectedHome.TrimEnd("\")) { return "own" }
    return "foreign:$found"
}

function Invoke-Vcvars([string] $vsRoot) {
    $bat = Join-Path $vsRoot "VC\Auxiliary\Build\vcvars64.bat"
    if (-not (Test-Path -LiteralPath $bat)) { throw "нет $bat" }
    cmd /c "`"$bat`" >nul 2>&1 && set" | ForEach-Object {
        if ($_ -match "^([^=]+)=(.*)$") { Set-Item -Path ("Env:" + $matches[1]) -Value $matches[2] }
    }
}

function Find-Tool([string] $pinned, [string[]] $fallbacks) {
    if ($pinned -ne "" -and (Test-Path -LiteralPath $pinned)) { return $pinned }
    foreach ($f in $fallbacks) { if ($f -ne "" -and (Test-Path -LiteralPath $f)) { return $f } }
    return ""
}

$Preflight = {
    $fail = 0
    if (-not (Test-Path -LiteralPath (Join-Path $Engine "CMakeLists.txt"))) {
        Say "ОТКАЗ: нет сборочного корня $Engine"; return 3 }
    $verFile = Join-Path $Engine "third_party\ggml\VERSION.txt"
    if (-not (Test-Path -LiteralPath $verFile)) { $verFile = Join-Path $Engine "third_party\strata-ggml\UPSTREAM.md" }
    $pinSha = if (Test-Path -LiteralPath $verFile) { (Get-Content -LiteralPath $verFile -First 1) } else { "нет файла версии" }
    Say "ggml в слитом дереве: $pinSha"
    if ($pinSha -notmatch "^3cf03257f") { Say "ОТКАЗ: ggml-пин слитого дерева не 3cf03257f"; return 3 }
    if (-not (Test-Path -LiteralPath $PinCache)) { Say "ОТКАЗ: нет кэша пина $PinCache"; return 2 }
    $cacheText = Get-Content -LiteralPath $PinCache -Raw
    $head = (& git -C $Src rev-parse --short HEAD) 2>&1
    Say "голова дерева: $head"
    $nvcc = Get-PinTool $cacheText "CMAKE_CUDA_COMPILER"
    foreach ($p in @(@($nvcc), @(Get-PinTool $cacheText "CMAKE_CXX_COMPILER"), @(Get-PinTool $cacheText "CMAKE_MAKE_PROGRAM"))) {
        if ($p[0] -eq "" -or -not (Test-Path -LiteralPath $p[0])) { Say "ОТКАЗ: инструмент пина недоступен: $p"; return 2 }
    }
    Say "nvcc: $nvcc"
    if (Test-Path -LiteralPath $BuildDir) {
        $bdCache = Join-Path $BuildDir "CMakeCache.txt"
        if (Test-Path -LiteralPath $bdCache) {
            $verdict = Test-OwnCache (Get-Content -LiteralPath $bdCache -Raw) $Engine
            Say "кэш сборочного дерева: $verdict"
            if ($verdict -like "foreign:*" -or $verdict -eq "no-home-line") { Say "ОТКАЗ: чужой или непонятный кэш в $BuildDir"; return 4 }
        }
    } else { Say "создам $BuildDir" }
    $busy = @(Get-Process -Name "nvcc", "cicc", "ptxas", "strata-q36", "cl" -ErrorAction SilentlyContinue)
    if ($busy.Count -gt 0) {
        Say ("ОТКАЗ: на стенде уже идут компиляции или точки ({0})" -f (($busy | ForEach-Object { $_.ProcessName }) -join " "))
        return 3
    }
    $freeGB = [math]::Round((Get-PSDrive (Split-Path $BuildDir -Qualifier).TrimEnd(":")).Free / 1GB, 1)
    Say ("свободно на томе сборки: {0} ГиБ" -f $freeGB)
    if ($freeGB -lt 25) { Say "ОТКАЗ: на томе сборки меньше 25 ГиБ"; return 3 }
    if (-not (Test-Path -LiteralPath $Hygiene)) { Say "ОТКАЗ: нет мерки гигиены $Hygiene"; return 2 }
    Say "префлайт: зелёный"
    return 0
}

$SelfTest = {
    Say "саботаж-контроль носителя"
    $tmp = Join-Path $env:TEMP ("kit-nommq-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $cmakeFiles = @((Join-Path $Engine "CMakeLists.txt")) + @(Get-ChildItem (Join-Path $Engine "cmake") -Filter *.cmake -Recurse | ForEach-Object FullName)
    $live = Get-LiveOptionNames $cmakeFiles
    $fake = @"
STRATA_MMQ:BOOL=ON
STRATA_MMQ_KQUANTS:BOOL=ON
STRATA_MMQ_TQ_OVERLAY:BOOL=ON
STRATA_PORTABLE:BOOL=ON
STRATA_ENABLE_CUDA:BOOL=ON
STRATA_GGML_DIR:PATH=C:/somewhere/llama-3cf
STRATA_BUILD_TESTS:BOOL=OFF
"@
    $r = Get-CarryFlags $fake $live
    $carried = $r.Carry -join " "
    $dropped = $r.Dropped -join " "
    Say ("перенесено: {0}" -f $carried)
    Say ("брошено апстримом: {0}" -f $dropped)
    if ($carried -notmatch "STRATA_PORTABLE=ON" -or $carried -match "STRATA_MMQ") { Say "ПРОВАЛ: перенос флагов неверен"; return 3 }
    if ($dropped -notmatch "STRATA_MMQ_TQ_OVERLAY=ON") { Say "ПРОВАЛ: мёртвая MMQ-опция не попала в брошенные"; return 3 }
    if ($carried -match "GGML_DIR") { Say "ПРОВАЛ: путь ggml переносится, хотя не должен"; return 3 }
    $vOwn = Test-OwnCache "CMAKE_HOME_DIRECTORY:INTERNAL=$Engine" $Engine
    $vForeign = Test-OwnCache "CMAKE_HOME_DIRECTORY:INTERNAL=E:\other\tree" $Engine
    $vNone = Test-OwnCache "BLA=1" $Engine
    Say ("исходы проверки кэша: own={0} foreign={1} none={2}" -f $vOwn, $vForeign, $vNone)
    if ($vOwn -ne "own" -or $vForeign -notlike "foreign:*" -or $vNone -ne "no-home-line") {
        Say "ПРОВАЛ: проверка кэша не различает свои/чужие/непонятные"; return 3 }
    $missCmake = Get-LiveOptionNames @((Join-Path $tmp "net-takogo.cmake"))
    Say ("несуществующий cmake-файл даёт ноль живых опций: {0}" -f ($missCmake.Count -eq 0))
    if ($missCmake.Count -ne 0) { Say "ПРОВАЛ: Get-LiveOptionNames не устойчив к битому входу"; return 3 }
    Remove-Item -Recurse -Force $tmp
    Say "саботаж-контроль: зелёный"
    return 0
}

$Configure = {
    $cacheText = Get-Content -LiteralPath $PinCache -Raw
    $cmakeFiles = @((Join-Path $Engine "CMakeLists.txt")) + @(Get-ChildItem (Join-Path $Engine "cmake") -Filter *.cmake -Recurse | ForEach-Object FullName)
    $flags = Get-CarryFlags $cacheText (Get-LiveOptionNames $cmakeFiles)
    Say ("перенесено опций: {0}; брошено: {1}" -f $flags.Carry.Count, $flags.Dropped.Count)
    foreach ($d in $flags.Dropped) { Say "  брошена (её нет в слитом дереве): $d" }
    $cxx = Get-PinTool $cacheText "CMAKE_CXX_COMPILER"
    $cc = Get-PinTool $cacheText "CMAKE_C_COMPILER"
    $nvcc = Get-PinTool $cacheText "CMAKE_CUDA_COMPILER"
    $ninja = Get-PinTool $cacheText "CMAKE_MAKE_PROGRAM"
    $arch = Get-PinTool $cacheText "CMAKE_CUDA_ARCHITECTURES"
    $vsRoot = ([regex]::Match($cxx, "^(.*?)\\VC\\Tools\\")).Groups[1].Value
    Say "vcvars: $vsRoot"
    Invoke-Vcvars $vsRoot
    $cmake = Find-Tool (Get-PinTool $cacheText "CMAKE_COMMAND") @(
        (Join-Path $Src ".venv\Scripts\cmake.exe"),
        (Join-Path $Engine ".venv\Scripts\cmake.exe"))
    if ($cmake -eq "") { Say "ОТКАЗ: cmake не найден"; return 2 }
    $ninja = Find-Tool $ninja @((Join-Path $Src ".venv\Scripts\ninja.exe"))
    if ($ninja -eq "") { Say "ОТКАЗ: ninja не найден"; return 2 }
    Say "cmake: $cmake ; ninja: $ninja"
    New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
    $cfgArgs = @("-S", $Engine, "-B", $BuildDir, "-G", "Ninja",
              "-DCMAKE_BUILD_TYPE=Release",
              "-DCMAKE_C_COMPILER=$cc", "-DCMAKE_CXX_COMPILER=$cxx",
              "-DCMAKE_CUDA_COMPILER=$nvcc", "-DCMAKE_MAKE_PROGRAM=$ninja",
              "-DCMAKE_CUDA_ARCHITECTURES=$arch",
              "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON") + $flags.Carry
    Say ("cmake -S {0} -B {1} -G Ninja {2} {3}" -f $Engine, $BuildDir, "-DCMAKE_CUDA_ARCHITECTURES=$arch", ($flags.Carry -join " "))
    $t0 = Get-Date
    & $cmake @cfgArgs 2>&1 | ForEach-Object { $Script:Lines.Add("cfg " + $_) }
    $rc = $LASTEXITCODE
    Say ("configure rc={0} за {1:N0} с" -f $rc, ((Get-Date) - $t0).TotalSeconds)
    if ($rc -ne 0) { return 5 }
    $newCache = Join-Path $BuildDir "CMakeCache.txt"
    $verdict = Test-OwnCache (Get-Content -LiteralPath $newCache -Raw) $Engine
    Say ("кэш после настройки: $verdict")
    if ($verdict -ne "own") { Say "ОТКАЗ: кэш указывает не на слитое дерево"; return 5 }
    foreach ($dead in @("STRATA_MMQ", "STRATA_MMQ_KQUANTS", "STRATA_MMQ_TQ_OVERLAY")) {
        if ((Get-Content -LiteralPath $newCache -Raw) -match "(?m)^$dead" ) { Say "ОТКАЗ: мёртвая опция $dead вернулась в кэш"; return 5 }
    }
    Say "настройка: зелёная"
    return 0
}

$Build = {
    $cacheText = Get-Content -LiteralPath (Join-Path $BuildDir "CMakeCache.txt") -Raw
    $cmake = Find-Tool (Get-PinTool $cacheText "CMAKE_COMMAND") @((Join-Path $Src ".venv\Scripts\cmake.exe"))
    if ($cmake -eq "") { Say "ОТКАЗ: cmake не найден для сборки"; return 2 }
    New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
    $t0 = Get-Date
    & $cmake --build $BuildDir --target strata strata-q36 -j $Jobs 2>&1 |
        ForEach-Object { $Script:Lines.Add("bld " + $_) }
    $rc = $LASTEXITCODE
    $dur = (Get-Date) - $t0
    Say ("build rc={0} за {1:N0} с" -f $rc, $dur.TotalSeconds)
    if ($rc -ne 0) { return 6 }
    foreach ($exe in @("strata.exe", "strata-q36.exe")) {
        $p = Join-Path $BuildDir $exe
        if (-not (Test-Path -LiteralPath $p)) { Say "ОТКАЗ: нет $p"; return 6 }
        Say ("{0} = {1:N0} Б, штамп {2:yyyy-MM-dd HH:mm:ss}" -f $exe, (Get-Item $p).Length, (Get-Item $p).LastWriteTime)
    }
    return 0
}

$Gate = {
    # Нативный python пишет предупреждения в stderr, а при ErrorActionPreference=Stop PowerShell
    # превращает такую строку в terminating error: блок обрывался до вердикта (rc=1 без причин).
    $ErrorActionPreference = "Continue"
    $hy = python -X utf8 $Hygiene --repo $Src --builddir $BuildDir --out (Join-Path $Log "hygiene-new.json") 2>&1
    $rc = $LASTEXITCODE
    Say ("мерка гигиены rc={0}" -f $rc)
    foreach ($l in $hy) { $Script:Lines.Add("hyg " + $l) }
    if ($rc -ne 0) { Say "ОТКАЗ: гигиена сборки красная"; return 7 }
    $pm = Join-Path $Src "tools\packaging\kit\ci\patch_markers.py"
    if (-not (Test-Path -LiteralPath $pm)) { Say "ОТКАЗ: нет мерки маркеров $pm"; return 2 }
    # Мерка требует ОБА носителя: реестр strata ищет ядра в strata-q36.exe и strata.exe, а при
    # одном --bin отвечает rc=2 «не переданы носители». Прежний вызов с одним exe принимал этот
    # отказ за «маркеров нет» и ронял приёмку, а саботаж ловил ровно то же самое - то есть
    # контроль ничего не контролировал (замер 19.11).
    function Invoke-Markers([string] $Dir, [string] $OutName) {
        $out = Join-Path $Log $OutName
        $o = python -X utf8 $pm --engine strata --bin (Join-Path $Dir "strata-q36.exe") `
            --bin (Join-Path $Dir "strata.exe") --out $out 2>&1
        $Script:Lines.Add("mark " + ($o -join " / "))
        return @{ rc = $LASTEXITCODE; json = $out }
    }
    # Положительный контроль: на пин-носителе мерка обязана дать rc=0 и полный набор - иначе
    # она слепа и цифровой прогон на новом exe ничего не стоит.
    $pinDir = Split-Path -Parent $PinCache
    $mPin = Invoke-Markers $pinDir "patch-markers-pin.json"
    $jPin = Get-Content -LiteralPath $mPin.json -Raw -Encoding UTF8 | ConvertFrom-Json
    Say ("контроль мерки на пине {0}: rc={1}, маркеров {2}/{3}" -f $pinDir, $mPin.rc,
         $jPin.markers_found, $jPin.markers_total)
    if ($mPin.rc -ne 0 -or $jPin.markers_found -ne $jPin.markers_total) {
        Say "ОТКАЗ: мерка маркеров не подтвердила пин-носитель - сравнение с новым exe невалидно"
        return 8
    }
    $m = Invoke-Markers $BuildDir "patch-markers-new.json"
    $j = Get-Content -LiteralPath $m.json -Raw -Encoding UTF8 | ConvertFrom-Json
    Say ("мерка маркеров на новом exe: rc={0}, маркеров {1}/{2}, пропавших {3}" -f `
         $m.rc, $j.markers_found, $j.markers_total, @($j.markers_missing).Count)
    foreach ($x in @($j.markers_missing)) { Say ("  ПРОПАЛ {0}" -f $x.token) }
    if ($m.rc -ne 0 -or $j.markers_found -ne $j.markers_total) {
        Say "ОТКАЗ: маркеры candidate неполны или мерка завершилась ошибкой"
        return 8
    }
    # Мутация: те же имена носителей, но содержимое без маркеров. Ожидается rc=1 (маркеры
    # не найдены) - rc=2 означал бы, что подмена не дошла до содержимого, rc=0 - мера пуста.
    $mut = Join-Path $Log "markers-mutation"
    New-Item -ItemType Directory -Force -Path $mut | Out-Null
    foreach ($n in @("strata-q36.exe", "strata.exe")) {
        Copy-Item -LiteralPath (Join-Path $BuildDir "CMakeCache.txt") -Destination (Join-Path $mut $n) -Force
    }
    $outMut = Join-Path $Log "patch-markers-mutation.json"
    python -X utf8 $pm --engine strata --bin (Join-Path $mut "strata-q36.exe") `
        --bin (Join-Path $mut "strata.exe") --out $outMut 2>&1 |
        ForEach-Object { $Script:Lines.Add("mut " + $_) }
    $rcS = $LASTEXITCODE
    $jS = if (Test-Path -LiteralPath $outMut) {
        Get-Content -LiteralPath $outMut -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
    Say ("мутационный контроль мерки маркеров: rc={0}, найдено {1}" -f $rcS,
         $(if ($jS) { $jS.markers_found } else { "нет json" }))
    $ErrorActionPreference = "Stop"
    if ($rcS -ne 1 -or -not $jS -or $jS.markers_found -ne 0) {
        Say "ОТКАЗ: мерка маркеров не ловит носитель без маркеров - приёмка не доказана"
        return 8
    }
    return 0
}

New-Item -ItemType Directory -Force -Path $Log | Out-Null
$rcAll = 0
switch ($Mode) {
    "preflight" { $rcAll = & $Preflight }
    "selftest" { $rcAll = & $SelfTest }
    "configure" { $rcAll = & $Preflight; if ($rcAll -eq 0) { $rcAll = & $Configure } }
    "build" { $rcAll = & $Build }
    "gate" { $rcAll = & $Gate }
    "all" {
        $rcAll = & $Preflight
        if ($rcAll -eq 0) { $rcAll = & $SelfTest }
        if ($rcAll -eq 0) { $rcAll = & $Configure }
        if ($rcAll -eq 0) { $rcAll = & $Build }
        if ($rcAll -eq 0) { $rcAll = & $Gate }
    }
}
Flush-Log $Mode
Say ("вердикт: rc={0}" -f $rcAll)
Flush-Log ($Mode + "-final")
exit $rcAll
