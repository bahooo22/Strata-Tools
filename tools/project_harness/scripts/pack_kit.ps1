<#
    Часть 4.4/4.6: сборка дерева портативного комплекта по манифесту и упаковка в zip - с гейтами.

    Это ЛОКАЛЬНЫЙ скрипт стенда (pwsh 7). В комплект входит только обвязка на PowerShell 5.1.

        pwsh -File harness\scripts\pack_kit.ps1                       # полная упаковка
        pwsh -File harness\scripts\pack_kit.ps1 -NoCudaRuntime        # тонкая версия без cublas
        pwsh -File harness\scripts\pack_kit.ps1 -SelfTest             # контроли без сборки и железа

    Почему по манифесту, а не «скопировать папку»: в dist\gpu-infer-kit лежат build-логи на
    мегабайты, рядом с ними - run\ и __pycache__, созданные самим комплектом при прогонах. Копия
    «что видит глаз» принесла бы этот мусор на чужую машину, и никто бы не заметил: архив
    открывался бы нормально.

    Гейты до того, как архив считается готовым:
      1. каждый обязательный файл манифеста существует - иначе комплект доезжает до чужой машины
         с «модуль не найден» вместо предупреждения;
      2. переносимость: в текстовых файлах дерева нет абсолютных путей стенда (D:\, F:\, C:\Users);
      3. сайдкары читаются: elf-proof.json, runtime-deps.json, build-measure.json - валидный JSON
         БЕЗ BOM (классификатор комплекта читает их json.loads, BOM ломает чтение);
      4. доказательство архитектур покрывает заявленные архитектуры, а замыкание зависимостей
         закрыто (missing пусто);
      5. zip открывается, число записей совпадает с деревом, внутри нет моделей (*.gguf);
      6. вес папки и zip - замер, а не оценка; он же уходит в kit-weight.json.

    Коды возврата: 0 - упаковано, все гейты зелёные; 1 - гейт упал; 2 - вход неверен (нет
    каталога, не найден обязательный файл, пустой манифест) - проверка не состоялась.
#>
[CmdletBinding()]
param(
    [string]$StrataBuild = "",
    [string]$LlamaBuild = "",
    [string]$KitSrc = "",
    [string]$Measures = "",
    [string]$Stage = "",
    [string]$Zip = "",
    [string]$CudaBin = "",
    [string]$Version = "",
    [switch]$NoCudaRuntime,
    [switch]$SelfTest
)

$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Корень стенда выводится из расположения скрипта (harness\scripts\..), а не из литерала: тот же
# файл обязан работать в копии дерева, где диска C: может не быть вовсе.
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

# Мусор, который создаётся самой жизнью комплекта и никогда не должен ехать в архив.
$EXCLUDE_DIRS = @('__pycache__', 'run', '.pytest_cache', 'logs')
$EXCLUDE_EXT = @('.log', '.jsonl', '.pyc', '.err', '.tmp')
# Меры, которые едут в комплект очищенными от путей стенда.
$SIDECARS = @("elf-proof.json", "runtime-deps.json", "build-measure.json")
# Пути стенда, которые делают «портативный» непригодным на чужой машине.
$STAND_PATH_RE = '(?i)([def]:\\|c:\\users\\)'

function Join2([string]$base, [string]$tail) {
    # Join-Path бросает исключение на несуществующем диске; здесь отказ обязан быть нашим текстом.
    if (-not $base) { return $tail }
    return ($base.TrimEnd('\', '/')) + '\' + $tail
}

function Get-KitFiles([string]$Dir) {
    if (-not (Test-Path -LiteralPath $Dir)) { throw "нет каталога $Dir - проверка не состоялась" }
    return @(Get-ChildItem -LiteralPath $Dir -Recurse -File -Force | Where-Object {
        $rel = $_.FullName.Substring($Dir.Length).TrimStart('\', '/')
        $parts = @($rel -split '[\\/]')
        $dirBad = @($parts[0..($parts.Count - 2)] | Where-Object { $_ -in $EXCLUDE_DIRS }).Count -gt 0
        $nameBad = $_.Extension -in $EXCLUDE_EXT
        -not $dirBad -and -not $nameBad
    })
}

function Test-NoStandPaths([string]$Dir) {
    # Читаем только текстовые файлы: в бинарниках путь сборки живёт в отладочной секции и на запуск
    # не влияет, а «найти подстроку в 300 МиБ» не является меркой переносимости.
    $hits = @()
    foreach ($f in (Get-KitFiles -Dir $Dir) | Where-Object {
                   $_.Extension -in @('.py', '.ps1', '.bat', '.json', '.md', '.txt', '.cmd') }) {
        $t = Get-Content -LiteralPath $f.FullName -Raw -Encoding UTF8
        if (-not $t) { continue }
        if ($t -match $STAND_PATH_RE) {
            $line = @($t -split "`r?`n" | Where-Object { $_ -match $STAND_PATH_RE })[0]
            $rel = $f.FullName.Substring($Dir.Length).TrimStart('\', '/')
            $hits += ("{0}: {1}" -f $rel, $line.Trim())
        }
    }
    return $hits
}

function Read-JsonNoBom([string]$Path, [string]$Label) {
    # BOM меряется первым байтом, а не «похоже ли содержимое на JSON»: с EF BB BF содержимое тоже
    # похоже, а json.loads в kit\classify.py на таком файле падает.
    if (-not (Test-Path -LiteralPath $Path)) { throw "${Label}: файл не найден ($Path)" }
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        throw "${Label}: в файле BOM (EF BB BF) - классификатор комплекта не сможет его прочитать"
    }
    if ($bytes.Length -eq 0) { throw "${Label}: файл пуст - проверка не состоялась" }
    $text = [System.Text.Encoding]::UTF8.GetString($bytes)
    return ($text | ConvertFrom-Json)
}

function Get-Manifest([string]$StrataBuild, [string]$LlamaBuild, [string]$KitSrc,
                      [string]$Measures, [string]$Cuda, [bool]$WithCudaRuntime) {
    $m = [ordered]@{}
    $m["bin\strata.exe"] = Join2 $StrataBuild "strata.exe"
    $m["bin\strata-q36.exe"] = Join2 $StrataBuild "strata-q36.exe"
    # llama-server.exe - тонкая обёртка (10 КиБ): вся логика в llama-server-impl.dll, и без неё
    # exe на чужой машине падает с «модуль не найден», а не с внятной причиной.
    $m["bin\llama-server.exe"] = Join2 $LlamaBuild "bin\llama-server.exe"
    $m["bin\llama-server-impl.dll"] = Join2 $LlamaBuild "bin\llama-server-impl.dll"
    foreach ($d in @("ggml.dll", "ggml-base.dll", "ggml-cpu.dll", "ggml-cuda.dll",
                     "llama.dll", "llama-common.dll", "mtmd.dll")) {
        $m["bin\$d"] = Join2 $LlamaBuild ("bin\" + $d)
    }
    if ($WithCudaRuntime) {
        # Замыкание снято меркой glm\scripts\kit_dll_deps_2026-11-11.py: cublas64 сам зовёт
        # cublasLt - вдвоём это 488 МиБ, и «тонкий» вариант обязан быть виден отдельным флагом.
        foreach ($d in @("cublas64_13.dll", "cublasLt64_13.dll")) { $m["bin\$d"] = Join2 $Cuda $d }
    }
    foreach ($f in @("detect.py", "classify.py", "gguf_meta.py", "recommend.py", "models.json",
                     "start.ps1")) { $m["kit\$f"] = Join2 $KitSrc $f }
    $m["START.bat"] = Join2 $KitSrc "START.bat"
    foreach ($f in @("elf-proof.json", "runtime-deps.json", "build-measure.json")) {
        $m[$f] = Join2 $Measures $f
    }
    foreach ($f in @("README.ru.md", "README.en.md")) { $m[$f] = Join2 $KitSrc $f }
    return $m
}

function Remove-StandPaths($Node) {
    # В комплект идут КОПИИ мер, а не сами меры: build-measure.json и elf-proof.json набиты
    # путями стенда (F:\CUDA\..., C:\Projects\...), и без этого прохода гейт переносимости
    # краснеет на законной сборке - либо молча протаскивает чужую машину в текст комплекта.
    # Доказательная сила - архитектуры, rc, размеры, время сборки - путями не является и остаётся.
    if ($Node -is [string]) {
        # Явный проход по совпадениям, а не `-replace паттерн, { scriptblock }`: второй вариант
        # в pwsh 7.6 вызывает скриптблок с настоящим Match (проверено: args=1 type=Match), но
        # подставляет в результат ПУСТУЮ строку - молчание, из-за которого пути исчезали бы
        # вместе с половиной текста меры.
        $pat = '[A-Za-z]:\\[^"<>|;,\s]*'
        $sb = [System.Text.StringBuilder]::new()
        $last = 0
        foreach ($mt in [regex]::Matches($Node, $pat)) {
            [void]$sb.Append($Node.Substring($last, $mt.Index - $last))
            [void]$sb.Append(($mt.Value -split '\\')[-1])
            $last = $mt.Index + $mt.Length
        }
        [void]$sb.Append($Node.Substring($last))
        return $sb.ToString()
    }
    if ($Node -is [System.Management.Automation.PSCustomObject]) {
        foreach ($p in @($Node.PSObject.Properties)) { $Node.($p.Name) = Remove-StandPaths $Node.($p.Name) }
        return $Node
    }
    if ($Node -is [System.Collections.IDictionary]) {
        foreach ($k in @($Node.Keys)) { $Node[$k] = Remove-StandPaths $Node[$k] }
        return ,$Node
    }
    if ($Node -is [System.Collections.IEnumerable]) {
        # Запятый перед $Node обязателен: `return $Node` в PowerShell раскрывает массив в конвейер,
        # и одноэлементный массив (а такие в мерах есть: список импортов у одиночного бинарника)
        # приезжает к вызывающему скаляром. Проверено меркой: $c.list становился строкой
        # "nvcc.exe", а $c.list[0] - символом 'n'. Мера в сайдкаре меняет форму, и classify.py
        # читает её иначе, чем задумано, - то есть копия меры/portable-набор расходятся молча.
        for ($i = 0; $i -lt $Node.Count; $i++) { $Node[$i] = Remove-StandPaths $Node[$i] }
        return ,$Node
    }
    return $Node
}

function Get-TreeBytes([string]$Dir) {
    $t = 0
    foreach ($f in (Get-ChildItem -LiteralPath $Dir -Recurse -File -Force)) { $t += $f.Length }
    return $t
}

function Format-Mib([long]$Bytes) { return ([math]::Round($Bytes / 1MB, 1)) }

function Test-StageSafe([string]$Measures, [string]$Stage) {
    # Возвращает текст отказа или пустую строку: упаковщик пишет очищенные копии мер в $Stage,
    # а перед этим сносит $Stage рекурсивно. Если каталог мер - он же или лежит под ним,
    # сырые меры (с путями сборки, из которых их и надо переснимать) исчезают в момент упаковки.
    # Именно так 11.11 и было: в dist\gpu-infer-kit-kitall остались только очищенные копии.
    $m = try { [System.IO.Path]::GetFullPath($Measures).TrimEnd('\', '/') } catch { "" }
    $s = try { [System.IO.Path]::GetFullPath($Stage).TrimEnd('\', '/') } catch { "" }
    if (-not $m -or -not $s) {
        return "каталоги мер ($Measures) и сборки ($Stage) не сводятся к полному пути"
    }
    if ($m -eq $s) {
        return "каталог мер и каталог сборки - один каталог ($m): Remove-Item снёс бы сырые меры"
    }
    if ($m.StartsWith($s + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        return "каталог мер $m лежит внутри сносимого каталога сборки $s"
    }
    return ""
}

if ($SelfTest) {
    $ErrorActionPreference = "Continue"
    $script:ok = 0; $script:bad = 0
    function Chk([string]$Name, $Got, $Want) {
        if ([string]$Got -eq [string]$Want) { $script:ok++; Write-Host "  ok   $Name" }
        else { $script:bad++; Write-Host "FAIL   ${Name}: получено '$Got', ожидалось '$Want'" }
    }
    Write-Host "pack_kit.ps1 selftest"
    Chk "Join2 без слэша" (Join2 "C:\a" "b") "C:\a\b"
    Chk "Join2 с пустой базой" (Join2 "" "b\c") "b\c"

    $tmp = Join2 ([System.IO.Path]::GetTempPath()) ("pack-kit-selftest-" +
               [Guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Directory -Force -Path (Join2 $tmp "kit\__pycache__") | Out-Null
    New-Item -ItemType Directory -Force -Path (Join2 $tmp "kit\run") | Out-Null
    Set-Content -LiteralPath (Join2 $tmp "detect.py") -Value "print(1)" -Encoding utf8NoBOM
    Set-Content -LiteralPath (Join2 $tmp "kit\__pycache__\detect.cpython-314.pyc") -Value "x" -Encoding utf8NoBOM
    Set-Content -LiteralPath (Join2 $tmp "kit\run\config.json") -Value "{}" -Encoding utf8NoBOM
    Set-Content -LiteralPath (Join2 $tmp "old.log") -Value "x" -Encoding utf8NoBOM
    Set-Content -LiteralPath (Join2 $tmp "models.json") -Value '{"p": "x"}' -Encoding utf8NoBOM
    $keep = Get-KitFiles -Dir $tmp
    Chk "мусор отсеян списком" $keep.Count 2
    Chk "pycache не просочился" (@($keep | Where-Object { $_.FullName -match '__pycache__' }).Count) 0
    Chk "run не просочился" (@($keep | Where-Object { $_.FullName -match '\\run\\' }).Count) 0
    Chk "*.log не просочился" (@($keep | Where-Object { $_.Extension -eq '.log' }).Count) 0

    Set-Content -LiteralPath (Join2 $tmp "models.json") -Value '{"p": "D:\models\x.gguf"}' -Encoding utf8NoBOM
    $hits = Test-NoStandPaths -Dir $tmp
    Chk "путь стенда найден" $hits.Count 1
    Chk "найден именно models.json" (@($hits | Where-Object { $_ -like 'models.json*' }).Count) 1
    Set-Content -LiteralPath (Join2 $tmp "models.json") -Value '{"p": "models/x.gguf"}' -Encoding utf8NoBOM
    Chk "чистое дерево - ноль находок" (Test-NoStandPaths -Dir $tmp).Count 0

    $bomPath = Join2 $tmp "sidecar.json"
    [System.IO.File]::WriteAllText($bomPath, '{"a": 1}', (New-Object System.Text.UTF8Encoding($true)))
    $threw = ""
    try { Read-JsonNoBom $bomPath "elf-proof" | Out-Null } catch { $threw = $_.Exception.Message }
    Chk "BOM в сайдкаре - отказ" ($threw -like "*BOM*") $true
    [System.IO.File]::WriteAllText($bomPath, '{"a": 1}', (New-Object System.Text.UTF8Encoding($false)))
    Chk "без BOM читается" (Read-JsonNoBom $bomPath "elf-proof").a 1
    $threw = ""
    try { Read-JsonNoBom (Join2 $tmp "no-such-file.json") "elf" | Out-Null } catch { $threw = $_.Exception.Message }
    Chk "отсутствующий сайдкар - отказ, а не null" ($threw -like "*не найден*") $true

    # Манифест обязан отказывать на несуществующем дереве сборки, а не молча давать короткий список.
    $threw = ""
    try {
        $mm = Get-Manifest "Q:\нет\build-kit" "Q:\нет\llama" $tmp $tmp "Q:\нет\cuda" $true
        foreach ($k in $mm.Keys) { if (-not (Test-Path -LiteralPath $mm[$k])) { throw "нет файла $k" } }
    } catch { $threw = $_.Exception.Message }
    Chk "несуществующая сборка - отказ манифеста" ($threw -like "нет файла*") $true

    # Развилка веса обязана быть видимой в самом манифесте: 488 МиБ cublas едут в архив только
    # в полной версии, и «тонкий» комплект с ними внутри был бы не тонким.
    $fat = Get-Manifest "Q:\нет\build-kit" "Q:\нет\llama" $tmp $tmp "Q:\нет\cuda" $true
    $thin = Get-Manifest "Q:\нет\build-kit" "Q:\нет\llama" $tmp $tmp "Q:\нет\cuda" $false
    Chk "полный манифест содержит cublas" (@($fat.Keys | Where-Object { $_ -like '*cublas*' }).Count) 2
    Chk "тонкий манифест без cublas" (@($thin.Keys | Where-Object { $_ -like '*cublas*' }).Count) 0

    # Очистка путей меряется отдельно от гейта: иначе «проход есть» неотличимо от «проход всё
    # съел» - контроль на прозе без путей ловит второй случай.
    Chk "путь сворачивается в имя файла" (Remove-StandPaths "C:\a\b\ggml-cuda.dll") "ggml-cuda.dll"
    Chk "проза без путей не меняется" (Remove-StandPaths "собрано и доказано") "собрано и доказано"
    $nested = '{"p": "D:\\models\\x.gguf", "list": ["F:\\CUDA\\cuda-13.3\\bin\\nvcc.exe"]}' | ConvertFrom-Json
    $clean = Remove-StandPaths $nested
    Chk "вложенные объект и массив вычищены" ($clean.p + "|" + $clean.list[0]) "x.gguf|nvcc.exe"
    # Форма меры важнее содержимого: массив из одного элемента обязан остаться массивом,
    # иначе скаляр вместо списка уедет в комплект и classify.py прочитает его по-другому.
    Chk "одноэлементный массив остался массивом" $clean.list.GetType().Name "Object[]"
    Chk "элементов в массиве как было" $clean.list.Count 1
    $multi = Remove-StandPaths ('{"a": ["C:\\x\\one.dll", "D:\\y\\two.dll"]}' | ConvertFrom-Json)
    Chk "многосточный массив вычищен поэлементно" ($multi.a -join ',') "one.dll,two.dll"

    # Защита каталога мер меряется до основного потока: отказ обязан быть текстом, а не «меры
    # исчезли между прогонами», и разные формы записи одного и того же пути не должны её обмануть.
    Chk "один каталог для мер и сборки - отказ" `
        ([bool](Test-StageSafe "C:\p\dist\kit" "C:\p\dist\kit")) $true
    Chk "каталог мер внутри сносимого - отказ" `
        ([bool](Test-StageSafe "C:\p\dist\measures" "C:\p\dist")) $true
    Chk "скосл и слэш в пути не обманывают мерку" `
        ([bool](Test-StageSafe "C:\p\dist\kit\" "C:/p/dist/kit")) $true
    Chk "раздельные каталоги проходят" `
        ([string](Test-StageSafe "C:\p\dist\measures" "C:\p\dist\stage\kit")) ""

    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "selftest: ok=$script:ok bad=$script:bad"
    # нижняя граница ЧИСЛА контролей (а не числа пройденных): упавший контроль уже даёт rc=1,
    # а rc=2 означает «мерку урезали» - две разные причины отказа нельзя путать.
    if (($script:ok + $script:bad) -lt 20) {
        Write-Host "ОТКАЗ: контролей меньше 20 - мерка деградировала (проверка не состоялась)"
        exit 2
    }
    if ($script:bad -gt 0) { exit 1 }
    exit 0
}

# ---------------- основной поток ----------------

if (-not $StrataBuild) { $StrataBuild = Join2 $root "engine\build-kit" }
if (-not $LlamaBuild) { $LlamaBuild = Join2 $root "llama-kit\build-kit" }
if (-not $KitSrc) { $KitSrc = Join2 $root "harness\kit" }
if (-not $Measures) { $Measures = Join2 $root "dist\gpu-infer-kit" }
if (-not $CudaBin) {
    # CUDA-тулчейн берётся из мер сборки: угадывать его путь нельзя, а без него тонкая версия
    # комплектуется молча и «портативность» превращается в требование установить CUDA вручную.
    $bmPath = Join2 $Measures "build-measure.json"
    if (Test-Path -LiteralPath $bmPath) {
        $CudaBin = (Read-JsonNoBom $bmPath "build-measure").cuda
        if ($CudaBin) { $CudaBin = Join2 $CudaBin "bin" }
        # В официальной установке CUDA 13.3 на Windows runtime-DLL лежат в bin\x64, а не в bin.
        if ($CudaBin -and -not (Test-Path -LiteralPath (Join2 $CudaBin "cublas64_13.dll")) -and
            (Test-Path -LiteralPath (Join2 $CudaBin "x64\cublas64_13.dll"))) {
            $CudaBin = Join2 $CudaBin "x64"
        }
    }
}
if (-not $Stage) { $Stage = Join2 $root "dist\stage\gpu-infer-kit" }
$clash = Test-StageSafe $Measures $Stage
if ($clash) { Write-Host "ОТКАЗ: $clash"; exit 2 }

foreach ($d in @($KitSrc, $Measures)) {
    if (-not (Test-Path -LiteralPath $d)) {
        Write-Host "ОТКАЗ: нет каталога $d - проверка не состоялась"; exit 2
    }
}
$withRuntime = -not $NoCudaRuntime
if ($withRuntime -and (-not $CudaBin -or -not (Test-Path -LiteralPath $CudaBin))) {
    Write-Host "ОТКАЗ: каталог CUDA-тулчейна не задан и не взят из build-measure.json:"
    Write-Host "      без него комплект лишён cublas, а -NoCudaRuntime вы включили явно не поэтому."
    Write-Host "      задайте -CudaBin <путь>\bin или упакуйте тонкую версию: -NoCudaRuntime"
    exit 2
}

$manifest = Get-Manifest $StrataBuild $LlamaBuild $KitSrc $Measures $CudaBin $withRuntime
if (-not $manifest.Count) { Write-Host "ОТКАЗ: манифест пуст - проверка не состоялась"; exit 2 }

# Отсутствие файла - это отказ, а не «упакуем что есть»: половину комплекта можно терять молча,
# и обнаружит это пользователь на чужой машине.
$absent = @()
foreach ($k in $manifest.Keys) { if (-not (Test-Path -LiteralPath $manifest[$k])) { $absent += $k } }
if ($absent) {
    Write-Host ("ОТКАЗ: нет обязательных файлов ({0}): {1}" -f $absent.Count, ($absent -join ', '))
    Write-Host "      сначала -Engines strata,llama в build_kit.ps1: файлы создаёт сборка"
    exit 2
}

if ($Version) {
    $ver = $Version
} else {
    $bm = Read-JsonNoBom (Join2 $Measures "build-measure.json") "build-measure"
    if (-not $bm.started) { Write-Host "ОТКАЗ: в build-measure.json нет started - версию взять неоткуда"; exit 2 }
    $ver = ([datetime]$bm.started).ToString("yyyy-MM-dd")
}
if (-not $Zip) { $Zip = Join2 $root ("dist\gpu-infer-kit-" + $ver + ".zip") }

Write-Host "комплект: $Stage ($($manifest.Count) файлов, версия $ver)"
# $Stage приходит параметром, а под ним - Remove-Item -Recurse. Опечатка в аргументе не имеет
# права сносить чужой каталог, поэтому удаляем только заведомо своё, внутри дерева стенда.
if (Test-Path -LiteralPath $Stage) {
    $stageFull = [System.IO.Path]::GetFullPath($Stage).TrimEnd('\')
    $rootFull = [System.IO.Path]::GetFullPath($root).TrimEnd('\')
    if (-not $stageFull.StartsWith($rootFull + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-Host "ОТКАЗ: каталог сборки $stageFull лежит вне $rootFull - удалять его я не буду"
        exit 2
    }
    Remove-Item -LiteralPath $Stage -Recurse -Force
}
$rcGate = 0
foreach ($k in $manifest.Keys) {
    $dst = Join2 $Stage $k
    $dir = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if ($k -in $SIDECARS) {
        # Мера стенда и копия меры для чужой машины - разные документы: числа и архитектуры
        # остаются, пути стенда вычищаются (иначе либо красный гейт, либо чужая машина в тексте).
        $obj = Remove-StandPaths (Read-JsonNoBom $manifest[$k] $k)
        [System.IO.File]::WriteAllText($dst, ($obj | ConvertTo-Json -Depth 12),
                                       (New-Object System.Text.UTF8Encoding($false)))
    } else {
        Copy-Item -LiteralPath $manifest[$k] -Destination $dst -Force
    }
}

# Гейт 1: дерево совпадает с манифестом поимённо - ни лишнего, ни потерянного при копировании.
$tree = Get-KitFiles -Dir $Stage
$treeNames = @($tree | ForEach-Object { $_.FullName.Substring($Stage.Length).TrimStart('\', '/').Replace('/', '\') })
$extra = @($treeNames | Where-Object { -not $manifest.Contains($_) })
if ($extra) {
    Write-Host ("ВНИМАНИЕ: в дереве есть лишнее ({0}): {1}" -f $extra.Count, ($extra -join ', '))
    $rcGate = 1
}
if ($treeNames.Count -ne $manifest.Count) {
    Write-Host "ВНИМАНИЕ: файлов $($treeNames.Count) при манифесте $($manifest.Count) - копирование прошло не полностью"
    $rcGate = 1
}

# Гейт 2: переносимость.
$hits = @(Test-NoStandPaths -Dir $Stage)
if ($hits) {
    Write-Host ("ВНИМАНИЕ: в комплекте остались пути стенда ({0}):" -f $hits.Count)
    foreach ($h in $hits) { Write-Host "      $h" }
    $rcGate = 1
} else {
    Write-Host "переносимость: путей стенда в текстовых файлах нет"
}

# Гейт 3-4: сайдкары читаемы и доказательны.
$elf = Read-JsonNoBom (Join2 $Stage "elf-proof.json") "elf-proof"
$deps = Read-JsonNoBom (Join2 $Stage "runtime-deps.json") "runtime-deps"
$bm = Read-JsonNoBom (Join2 $Stage "build-measure.json") "build-measure"
$want = @($elf.want_archs)
# Обёртка (llama-server.exe - 10 КиБ, весь CUDA-код в ggml-cuda.dll) fatbin не несёт физически.
# Требовать от неё покрытия архитектур значит иметь всегда красный гейт на удачной сборке;
# носители помечены carries_cuda в сайдкаре, а заодно пустой список носителей - это «доказательства
# нет», а не «доказывать нечего».
$payloads = @($elf.binaries | Where-Object { $_.carries_cuda -ne $false })
if (-not $payloads) {
    Write-Host "ВНИМАНИЕ: в elf-proof.json нет ни одного носителя CUDA-кода - универсальность не доказана"
    $rcGate = 1
}
# sm_120a — тот же cc 12.0 в архитектурно-специфичной форме; классификатор комплекта
# сворачивает суффикс (arch_code), и гейт упаковки обязан мерить так же. Иначе удачная сборка
# 120a навсегда красит архив: ggml-cuda.dll 10.11 несёт sm_120a, а не буквальный sm_120.
function Get-ArchCode([string]$a) { if ($a -match '^sm_(\d+)') { return $Matches[1] } return $a }
foreach ($b in $payloads) {
    $have = @($b.cubin_archs | ForEach-Object { Get-ArchCode $_ } | Select-Object -Unique)
    $missingArch = @($want | Where-Object { (Get-ArchCode $_) -notin $have })
    if ($missingArch) {
        Write-Host ("ВНИМАНИЕ: {0}: нет cubin для {1} (в файле: {2}) - универсальность не доказана" -f `
                    $b.label, ($missingArch -join ','), (@($b.cubin_archs) -join ','))
        $rcGate = 1
    }
}
Write-Host ("elf-proof: архитектур заявлено {0}, носителей CUDA-кода {1} из {2} бинарников" -f `
            $want.Count, $payloads.Count, @($elf.binaries).Count)
if (@($deps.missing).Count) {
    Write-Host ("ВНИМАНИЕ: зависимости не замкнуты: {0}" -f (@($deps.missing) -join '; '))
    $rcGate = 1
}
if ($withRuntime) {
    foreach ($lib in @($deps.cuda_runtime_to_copy)) {
        if (-not (Test-Path -LiteralPath (Join2 $Stage ("bin\" + $lib.name)))) {
            Write-Host "ВНИМАНИЕ: $lib.name нужна по замеру импортов, в комплекте её нет"
            $rcGate = 1
        }
    }
}
if ($bm.result -and $bm.result -ne "собрано и доказано") {
    Write-Host "ВНИМАНИЕ: build-measure.json говорит '$($bm.result)' - в комплект идёт недоказанная сборка"
    $rcGate = 1
}

# Гейт 5: zip открывается, записей столько же, моделей внутри нет.
$zipDir = Split-Path -Parent $Zip
if (-not (Test-Path -LiteralPath $zipDir)) { New-Item -ItemType Directory -Force -Path $zipDir | Out-Null }
if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
[System.IO.Compression.ZipFile]::CreateFromDirectory($Stage, $Zip,
    [System.IO.Compression.CompressionLevel]::Optimal, $false)
$check = [System.IO.Compression.ZipFile]::OpenRead($Zip)
try {
    $names = @($check.Entries | ForEach-Object { $_.FullName.Replace('/', '\') })
    $gguf = @($names | Where-Object { $_ -like '*.gguf' })
    $badInZip = @($names | Where-Object { $_ -match '__pycache__|\\run\\|\.log$|\.jsonl$|\.pyc$' })
} finally { $check.Dispose() }
if ($gguf) { Write-Host ("ВНИМАНИЕ: в архив попали модели: {0}" -f ($gguf -join ', ')); $rcGate = 1 }
if ($badInZip) { Write-Host ("ВНИМАНИЕ: мусор в архиве: {0}" -f ($badInZip -join ', ')); $rcGate = 1 }
if ($names.Count -ne $manifest.Count) {
    Write-Host ("ВНИМАНИЕ: в zip {0} записей при манифесте {1}" -f $names.Count, $manifest.Count)
    $rcGate = 1
}

# Гейт 6: вес.
$treeBytes = Get-TreeBytes $Stage
$zipBytes = (Get-Item -LiteralPath $Zip).Length
$weight = [ordered]@{
    version = $ver
    files = $manifest.Count
    with_cuda_runtime = $withRuntime
    tree_bytes = $treeBytes
    tree_mib = Format-Mib $treeBytes
    zip_bytes = $zipBytes
    zip_mib = Format-Mib $zipBytes
    cuda_runtime_bytes = [long]($deps.cuda_runtime_to_copy_bytes)
    entries_in_zip = $names.Count
    gate = if ($rcGate -eq 0) { "зелёные" } else { "есть провалы" }
}
[System.IO.File]::WriteAllText((Join2 $Measures "kit-weight.json"),
    ($weight | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))
Write-Host ("вес: дерево {0} МиБ, zip {1} МиБ, CUDA-рантайм {2} МиБ, файлов {3}" -f `
            $weight.tree_mib, $weight.zip_mib, (Format-Mib ([long]$deps.cuda_runtime_to_copy_bytes)), $manifest.Count)
Write-Host "архив: $Zip"
Write-Host "меры веса: $(Join2 $Measures 'kit-weight.json')"
if ($rcGate -ne 0) { Write-Host "ИТОГ: гейты упаковки упали - архив считать готовым нельзя"; exit 1 }
Write-Host "ИТОГ: комплект упакован, гейты зелёные"
exit 0
