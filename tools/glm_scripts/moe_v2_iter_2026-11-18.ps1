# Итерация compat-порта STRATA_MMQ_API_V2: configure + сборка таргетов strata_mmq и strata_kq
# движка на НОВОЙ голове llama.cpp (C:\Projects\Strata-3060Ti\llama.cpp), в отдельное дерево
# build-api-v2. Дерево production (engine\build-kit-portable) и bin/ не трогаются.
# Режимы: all (configure+mmq-таргеты) | configure | build | full (configure с -Archs + сборка strata и strata-q36).
# Логи: E:\tmp\moe_v2_configure.log / moe_v2_build.log.  Возвраты: 0 зелёный; 1 отказ configure; 2 отказ build;
# 3 конвейер не выдал строк / проба не включилась / кэш чужой.
param(
    [string]$Mode = "all",
    [string]$Archs = "86;89;120",
    [string]$Src = "C:\Projects\Strata-3060Ti\engine",
    [string]$Bd = "C:\Projects\Strata-3060Ti\engine\build-api-v2",
    [string]$GgmlDir = "C:\Projects\Strata-3060Ti\llama.cpp",
    # 18.11 (r3): дополнительные cmake-определения через «;». Нужны, потому что носитель обязан
    # собираться не только с дефолтным набором опций: trellis-оверлей на новой голове ещё не
    # портирован (его CUDA-единицы в сборке не появились), а без -DSTRATA_MMQ_TQ_OVERLAY=OFF
    # нога не собирается вообще.
    [string]$Extra = ""
)

$src   = $Src
$bd    = $Bd
$ggml  = $GgmlDir
# .venv живёт в основном checkout (он в .gitignore и в worktree не попадает), поэтому venv
# ищется от основного дерева, а не от $src.
$venvRoot = "C:\Projects\Strata-3060Ti\engine"
$venvBin = Join-Path $venvRoot ".venv\Scripts"
$vs    = "f:\Program Files\Microsoft Visual Studio\18\Professional"
$vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
if (-not (Test-Path $vcvars)) { Write-Host "ОТКАЗ: не найден $vcvars"; exit 3 }
if (-not (Test-Path $venvBin)) { Write-Host "ОТКАЗ: venv не найден: $venvBin"; exit 3 }
if (-not (Test-Path (Join-Path $src "CMakeLists.txt"))) { Write-Host "ОТКАЗ: в $src нет CMakeLists.txt"; exit 3 }
# vcvars64 не наследуется в PowerShell: вытаскиваем из него переменные среды прогоном cmd /c set
# (паттерн build_kit.ps1:986-1006).  Импорт обязан оставить след: без него configure падает
# «No CMAKE_CXX_COMPILER» (проверено 18.11).
$vcvarsSeen = $false
cmd /c "`"$vcvars`" >nul 2>&1 && set" | ForEach-Object {
    if ($_ -match '^(.*?)=(.*)$') { Set-Item -Path ("env:" + $matches[1]) -Value $matches[2]; $vcvarsSeen = $true }
}
if (-not $vcvarsSeen) { Write-Host "ОТКАЗ: cmd /c vcvars64 && set не выдал ни одной переменной"; exit 3 }
# Порядок как в build_kit.ps1: vcvars-импорт первым, затем venv и CUDA-бин добавляются в начало PATH,
# чтобы cmake/nvcc от них, а не от vcvars, взяли верх.
$env:PATH = "$venvBin;F:\CUDA\cuda-13.3-kit\bin;" + $env:PATH
$cmake = Join-Path $venvBin "cmake.exe"
# Логи с именем дерева: сборка порта в worktree не должна затирать логи прежнего запуска.
$_tag = Split-Path -Leaf $bd
$cfgLog = "E:\tmp\moe_v2_$($_tag)_configure.log"
$bldLog = "E:\tmp\moe_v2_$($_tag)_build.log"

function Capture-Step([string]$LogFile, [scriptblock]$Body) {
    # Паттерн Invoke-Capture из build_kit.ps1: LASTEXITCODE наружу из Measure-Command не виден,
    # лог пишем сами, пустой вывод = команда не запустилась (не «тихий успех»).
    $lines = @(& $Body *>&1 | ForEach-Object { "$_" })
    if ($lines.Count -eq 0) { throw "конвейер не выдал ни строки - команда не запустилась (лог $LogFile)" }
    $lines | Out-File -FilePath $LogFile -Encoding utf8
    return $LASTEXITCODE
}

if ($Mode -in @("all", "configure", "full")) {
    if (Test-Path (Join-Path $bd "CMakeCache.txt")) {
        $line = Select-String -Path (Join-Path $bd "CMakeCache.txt") -Pattern '^CMAKE_HOME_DIRECTORY:INTERNAL=(.+)$' | Select-Object -First 1
        if (-not $line) {
            # Частично написанный кэш упавшего configure (18.11: «No CMAKE_CXX_COMPILER») -
            # удалить кэш и CompilerId-остатки, иначе повторный configure застревает на них.
            Write-Host "частичный кэш без CMAKE_HOME_DIRECTORY - чищу кэш и CMakeFiles"
            Remove-Item -Recurse -Force (Join-Path $bd "CMakeCache.txt"), (Join-Path $bd "CMakeFiles") -ErrorAction SilentlyContinue
        } else {
            $home_ = $line.Matches[0].Groups[1].Value.TrimEnd('\', '/')
            if ($home_.Replace('\', '/') -ne $src.Replace('\', '/')) {
                Write-Host "ОТКАЗ: кэш $bd указывает на $home_, а нужен ${src} - перенесённый кэш врёт"
                exit 3
            }
        }
    }
    # Флаги - копия configure-блока build_kit.ps1:1103-1108.  Arch: итерация строит только 86
    # (быстрее ловить ошибки nvcc); полная сборка новой ноги обязана совпасть с пин-сборкой bin/
    # (86;89;120, замерено по CMakeCache build-kit-portable 18.11) - режим full с -Archs.
    $archList = if ($Mode -eq "full") { $Archs } else { "86" }
    $cfgArgs = @(
        "-S", $src, "-B", $bd, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        "-DSTRATA_ENABLE_CUDA=ON", "-DSTRATA_MMQ=ON",
        "-DSTRATA_BUILD_TESTS=OFF", "-DSTRATA_PORTABLE=ON",
        "-DCMAKE_CUDA_ARCHITECTURES=$archList",
        "-DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3-kit\bin\nvcc.exe",
        "-DSTRATA_GGML_DIR=$ggml"
    )
    if ($Extra) {
        $extraList = @($Extra -split ";" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        $cfgArgs += $extraList
        Write-Host "дополнительные определения configure: $($extraList -join ' ')"
    }
    $rcCfg = Capture-Step $cfgLog { & $cmake @cfgArgs }
    Write-Host ("configure rc={0} (лог {1})" -f $rcCfg, $cfgLog)
    Select-String -Path $cfgLog -Pattern "STRATA_MMQ_API_V2|STRATA_MMQ_TAB|Configuring done|CMake Error" | ForEach-Object { Write-Host $_.Line }
    if ($rcCfg -ne 0) {
        Get-Content $cfgLog -Tail 40 | ForEach-Object { Write-Host $_ }
        exit 1
    }
    # Проба обязана сработать: без неё вся #if-ветка V2 молча не включится.
    $hit = Select-String -Path $cfgLog -Pattern "STRATA_MMQ_API_V2 on" | Select-Object -First 1
    if (-not $hit) { Write-Host "ОТКАЗ: проба STRATA_MMQ_API_V2 не включилась на новом GgmlDir"; exit 3 }
    Write-Host "проба STRATA_MMQ_API_V2: включена"
}

if ($Mode -in @("all", "build", "full")) {
    $targets = if ($Mode -eq "full") { @("strata", "strata-q36") } else { @("strata_mmq", "strata_kq") }
    $rcBld = Capture-Step $bldLog { & $cmake --build $bd --target $targets -j 4 }
    Write-Host ("build rc={0} (лог {1})" -f $rcBld, $bldLog)
    if ($rcBld -ne 0) {
        # Хвост ошибок: последние строки с 'error' и хвост лога
        Get-Content $bldLog -Tail 120 | ForEach-Object { Write-Host $_ }
        exit 2
    }
    $errs = @(Select-String -Path $bldLog -Pattern "error" | Select-Object -First 5)
    if ($errs.Count -gt 0) { Write-Host "внимание: в логе есть 'error' при rc=0:"; $errs | ForEach-Object { Write-Host $_.Line } }
    Write-Host ("сборка {0} на новой голове зелёная" -f ($targets -join " + "))
    exit 0
}
