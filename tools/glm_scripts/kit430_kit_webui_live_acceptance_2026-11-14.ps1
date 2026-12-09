#Requires -Version 7.0
<#
.SYNOPSIS
    Живая приёмка П.4 задачи #361: веб-морда обоих движков на СОБРАННОМ комплекте, плюс
    краснеющий саботаж П.3 на настоящих носителях.

.DESCRIPTION
    Почему отдельный прогон, а не -SelfTest: самопроверка pack_kit меряет логику гейтов на
    выдуманном дереве. Здесь те же гейты вызываются по-настоящему - реальные деревья сборки,
    реальный интерпретатор из кэша, реально скачанные колёса, реальный HTTP на реальном порту.
    Ни один шаг не дублирует чужую мерку: упаковка - pack_kit.ps1, состав архива - bsdtar по
    списку записей, жизнь морды - smoke_kit.ps1, точка входа пользователя - kit\start.ps1.

    Шаги:
      1. носители (нет входа = rc=2, «проверка не состоялась», а не «всё чисто»);
      2. колёса: pack_kit -VendorWheels -VendorOut;
      3. упаковка реальных деревьев (hardlink-зеркало, стенд не трогается);
      4. состав zip: замыкание serve.server, статика serve\web, чат-шаблон, vendor по ABI,
         kit\runtime\python\python.exe, моделей (*.gguf) в архиве нет;
      5. распаковка и ПРОБА ИМПОРТА БЕЗ PYTHONPATH тем же интерпретатором, что едет в архив:
         дописан ли вендор в ._pth (ВНИМАНИЕ из текста задачи: PYTHONPATH при ._pth игнорируется
         молча, поэтому переменная среды - не доказательство);
      6. штатная точка входа: kit\start.ps1 -Engine strata -DryRun (Windows PowerShell 5.1, как у
         пользователя) -> запись run\strata.json и готовая строка запуска на serve\server.py;
      7. экстракция токенизатора tools\strata_tokenizer.py дважды: vocab.json появляется, а SHA256
         и числа vocab/merges из stdout не меняются (идемпотентность). Носитель -TokModel обязан
         нести tokenizer.ggml.tokens И tokenizer.ggml.merges: фикстура без них отваливается
         законным ValueError, и принимать её за дефект комплекта нельзя.
      8. smoke_kit.ps1 -KitDir <распакованный>: llama-нога (/props + GET / из встроенного UI) и
         Страта-нога (serve\server.py из бандла), честные коды возврата;
      9. саботаж на зеркале исходников: serve\web\index.html и serve\frontend.py по очереди -
         приёмка обязана упасть и назвать файл по имени; перед ними тот же гейт по чистому
         зеркалу обязан быть зелёным, иначе красное объясняется зеркалом, а не удалением.

    Коды возврата: 0 - все шаги зелёные; 1 - есть находка; 2 - входов нет, прогон не состоялся.

.EXAMPLE
    pwsh -NoProfile -File glm\scripts\kit430_kit_webui_live_acceptance_2026-11-14.ps1
#>
param(
    [string]$Work = 'C:\tmp\kit430',
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$TokModel = 'D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf',
    [string]$CudaBin = 'F:\CUDA\cuda-13.3\bin',
    [string]$Version = '2026-11-14',
    [int]$WaitSec = 150,
    [int]$PortStart = 8082,
    [switch]$SkipSmoke
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$Repo = Join-Path $Stand 'engine'
$Pack = Join-Path $Repo 'packaging\kit\ci\pack_kit.ps1'
$Smoke = Join-Path $Repo 'packaging\kit\ci\smoke_kit.ps1'
$SbStrata = Join-Path $Repo 'build-kit'
$SbLlama = Join-Path $Stand 'llama-kit\build-kit-cold\bin'
$MeasuresSrc = Join-Path $Stand 'dist\gpu-infer-kit-measures'
$TARW = 'C:\Windows\System32\tar.exe'
$PS51 = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

$script:ok = 0
$script:bad = 0
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Chk([string]$name, $got, $exp) {
    if ([string]$got -eq [string]$exp) {
        $script:ok++
        Write-Host "ok   $name"
    } else {
        $script:bad++
        Write-Host "BAD  $name : получено '$got', ожидалось '$exp'"
    }
}

function Step([string]$name) {
    Write-Host ''
    Write-Host "== $name =="
}

# Start-Process в 5.1 и 7 склеивает массив аргументов через пробел и сам кавычки НЕ ставит:
# путь с пробелом разъезжается на два аргумента. Замер 14.11: -VendorPython 'C:\Program
# Files\Python314\python.exe' дошёл до pack_kit как 'C:\Program' и отказ был про интерпретатор,
# а не про упаковку. Кавычит вызывающий, поэтому ровно здесь.
function Run([string]$exe, [string[]]$argv, [string]$log) {
    $q = @($argv | ForEach-Object {
        $s = [string]$_
        if ($s -match '\s' -and -not $s.StartsWith('"')) { '"' + $s + '"' } else { $s }
    })
    $p = Start-Process -FilePath $exe -ArgumentList $q -NoNewWindow -Wait -PassThru `
                       -RedirectStandardOutput "$log.out" -RedirectStandardError "$log.err"
    return $p.ExitCode
}

function Show([string]$log, [string]$pattern, [int]$max) {
    $hits = @(Get-Content "$log.out", "$log.err" -ErrorAction SilentlyContinue |
              Where-Object { $_ -and ($_ -match $pattern) })
    if (-not $hits) { Write-Host "      | нет строк по шаблону '$pattern'" }
    $hits | Select-Object -First $max | ForEach-Object { Write-Host ("      | {0}" -f $_.Trim()) }
    return $hits
}

# Hardlink вместо копирования: дерево сборки весит гигабайты, а саботажу достаточно, чтобы
# удаление коснулось только зеркала (hardlink снимается, оригинал на месте). Откат на копирование
# - не «вежливость», а единственный способ не потерять шаг на томе, где hardlink запрещён.
function Link-Tree([string]$src, [string]$dst, [string[]]$skipDirs) {
    if (-not (Test-Path -LiteralPath $src)) { return -1 }
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    $n = 0
    foreach ($f in @(Get-ChildItem -LiteralPath $src -File -Recurse -Force -ErrorAction SilentlyContinue)) {
        $rel = $f.FullName.Substring($src.Length).TrimStart('\', '/')
        $parts = @($rel -split '[\\/]')
        if (@($parts | Where-Object { $skipDirs -contains $_ }).Count) { continue }
        $d = Join-Path $dst $rel
        $dd = Split-Path -Parent $d
        if (-not (Test-Path -LiteralPath $dd)) { New-Item -ItemType Directory -Force -Path $dd | Out-Null }
        try { New-Item -ItemType HardLink -Path $d -Target $f.FullName -ErrorAction Stop | Out-Null }
        catch { Copy-Item -LiteralPath $f.FullName -Destination $d -Force }
        $n++
    }
    return $n
}

# ------------------------------------------------------------------ 1. носители
Step '1. носители'
$need = [ordered]@{
    'упаковщик pack_kit.ps1'   = $Pack
    'гейт жизни smoke_kit.ps1' = $Smoke
    'дерево сборки Страты'     = $SbStrata
    'дерево сборки llama'      = $SbLlama
    'меры sidecar'             = $MeasuresSrc
    'крошечная GGUF'           = $Model
    'корень репозитория'       = $Repo
    'CUDA-рантайм'             = $CudaBin
    'bsdtar'                   = $TARW
}
foreach ($k in $need.Keys) {
    if (-not (Test-Path -LiteralPath $need[$k])) {
        Write-Host "ОТКАЗ: нет носителя '$k' -> $($need[$k]) - приёмка не состоялась"
        exit 2
    }
    Write-Host ("  {0,-26} {1}" -f $k, $need[$k])
}
if ($Work -notmatch '^[A-Za-z]:[\\/]') {
    Write-Host "ОТКАЗ: -Work '$Work' не абсолютный путь с буквой диска - приёмка не состоялась"
    Write-Host '  причина: drive-relative путь (например C:tmpkit477) создаётся в текущем каталоге диска,'
    Write-Host '  колёса и зеркало уходят туда, а pack_kit ищет их по другому пути - гейт краснеет молча,'
    Write-Host '  но краснеет НЕ по комплекту. Следы правки: Git Bash съедает обратные слеши в "-Work C:\tmp\x".'
    exit 2
}
if (Test-Path -LiteralPath $Work) {
    Write-Host "ОТКАЗ: $Work уже существует - прогон обязан быть на чистом дереве"
    exit 2
}
New-Item -ItemType Directory -Force -Path $Work, (Join-Path $Work 'measures'),
          (Join-Path $Work 'mirror') | Out-Null
Chk 'рабочий каталог создан' (Test-Path -LiteralPath $Work) $true

# ------------------------------------------------------------------- 2. колёса
Step '2. колёса: pack_kit -VendorWheels'
$vendor = Join-Path $Work 'vendor'
$wheelArgv = @('-NoProfile', '-NonInteractive', '-File', $Pack, '-VendorWheels', '-VendorOut', $vendor)
$pyHost = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($pyHost) { $wheelArgv += @('-VendorPython', $pyHost) }
$rcWheel = Run 'pwsh' $wheelArgv (Join-Path $Work 'wheel')
Chk 'rc(-VendorWheels)' $rcWheel 0
$vc = @(Get-ChildItem -LiteralPath $vendor -File -Recurse -ErrorAction SilentlyContinue)
$vb = [long](@($vc | ForEach-Object { $_.Length }) | Measure-Object -Sum).Sum
Write-Host ("  колёса: {0} файлов / {1} Б в {2}" -f $vc.Count, $vb, $vendor)
Show (Join-Path $Work 'wheel') '^колёса:' 6 | Out-Null
Chk 'колёса распакованы неоткуда-не-пусто' ($vc.Count -gt 0) $true
foreach ($m in @('regex', 'markupsafe')) {
    # Раскладка вендора: <vendor>\<abi>\<пакет>\... - между vendor\ и пакетом стоит имя ABI-каталога.
    # Цифр в нём ТРИ (cp311..cp315): {2} требует ровно две и затем разделитель, которого в cp311 нет, и
    # мера краснела на собранном дереве (14.11: -like 25/30 файлов против -match 0). {2,3} - чтобы гейт
    # пережил следующий major питона, а не был привязан к трём цифрам навсегда.
    $found = @($vc | Where-Object { $_.FullName -match '\\vendor\\cp[0-9]{2,3}\\' + [regex]::Escape($m) + '\\' })
    $pyd = @($found | Where-Object { $_.Extension -eq '.pyd' })
    Write-Host ("  вендор {0,-11} файлов: {1,3} | .pyd: {2}" -f $m, $found.Count, $pyd.Count)
    Chk "вендор: $m лежит в ABI-каталоге cp3xx" ($found.Count -gt 0) $true
    Chk "вендор: $m дал бинарный модуль .pyd" ($pyd.Count -gt 0) $true
}
Chk 'вендор: jinja2 в py3-none-any' `
    (@($vc | Where-Object { $_.FullName -like '*vendor\py3-none-any\jinja2\*' }).Count -gt 0) $true

# ------------------------------------------------- 3. зеркало носителей и упаковка
Step '3. зеркало producer-деревьев и реальная упаковка'
$sbStr = Join-Path $Work 'strata'
$sbLlm = Join-Path $Work 'llama\bin'
New-Item -ItemType Directory -Force -Path $sbStr, $sbLlm | Out-Null
foreach ($d in @(@{ s = $SbStrata; t = $sbStr }, @{ s = $SbLlama; t = $sbLlm })) {
    foreach ($f in @(Get-ChildItem -LiteralPath $d.s -File -ErrorAction SilentlyContinue |
                     Where-Object { $_.Extension -in @('.exe', '.dll') })) {
        try { New-Item -ItemType HardLink -Path (Join-Path $d.t $f.Name) -Target $f.FullName -ErrorAction Stop | Out-Null }
        catch { Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $d.t $f.Name) -Force }
    }
}
foreach ($j in @('build-measure.json', 'elf-proof.json', 'runtime-deps.json')) {
    Copy-Item -LiteralPath (Join-Path $MeasuresSrc $j) -Destination (Join-Path $Work 'measures') -Force
}
$nbStr = @(Get-ChildItem $sbStr -File).Count
$nbLlm = @(Get-ChildItem $sbLlm -File).Count
Write-Host ("  зеркало: strata {0} exe/dll, llama {1} exe/dll, меры 3" -f $nbStr, $nbLlm)
if ($nbStr -lt 3 -or $nbLlm -lt 5) {
    Write-Host 'ОТКАЗ: зеркало неполное - на таком состав комплекта не меряется'
    exit 2
}
$stage = Join-Path $Work 'stage\gpu-infer-kit'
$zip = Join-Path $Work ("gpu-infer-kit-{0}.zip" -f $Version)
$rcPack = Run 'pwsh' @('-NoProfile', '-NonInteractive', '-File', $Pack,
                       '-StrataBuild', $sbStr, '-LlamaBuild', (Join-Path $Work 'llama'),
                       '-Measures', (Join-Path $Work 'measures'), '-Stage', $stage,
                       '-Zip', $zip, '-VendorStage', $vendor, '-RepoSrc', $Repo,
                       '-CudaBin', $CudaBin, '-Version', $Version) (Join-Path $Work 'pack')
Chk 'rc(pack_kit реальные деревья)' $rcPack 0
Show (Join-Path $Work 'pack') 'замыкание|долейка|колёса|интерпретатор|вес|ОТКАЗ' 22 | Out-Null
if ($rcPack -ne 0) {
    Write-Host 'ОТКАЗ: упаковка красная - дальнейшие шаги мерить нечем'
    Show (Join-Path $Work 'pack') '.' 40 | Out-Null
    exit 1
}
Chk 'архив на месте' (Test-Path -LiteralPath $zip) $true
Chk 'архив не пустой' ((Get-Item -LiteralPath $zip).Length -gt 1000000) $true

# ----------------------------------------------------------- 4. состав архива
Step '4. состав архива по списку записей'
# bsdtar печатает CRLF и обратные слеши; нормализация до матчинга, иначе сравнение путей
# краснеет на переносе строки, а не на составе.
$list = @(& $TARW -t -f $zip) | ForEach-Object { ($_ -replace '\r', '' -replace '\\', '/').Trim() } |
        Where-Object { $_ }
Write-Host ("  записей: {0}" -f $list.Count)
# Порог обязан быть доказан манифестом упаковщика, а не выдуманным числом. Срез 14.11: приёмка
# требовала «> 3000 записей», тогда как полный комплект по манифесту - 1143 (kit-weight.json:
# files=1143, entries_in_zip=1143). Красный порог на зелёном архиве ровно так же обесценивает меру,
# как и молча пропускаемая группа, поэтому сверяются число записей и состав по каждой группе
# раскладки - уже по настоящему списку записей zip, а не по дереву stage.
$wFile = Join-Path $Work 'measures\kit-weight.json'
Chk 'манифест веса на месте' (Test-Path -LiteralPath $wFile) $true
$w = $null
if (Test-Path -LiteralPath $wFile) {
    try { $w = Get-Content -LiteralPath $wFile -Raw | ConvertFrom-Json } catch { Write-Host "      | манифест не читается: $($_.Exception.Message)" }
}
if ($null -eq $w) {
    Write-Host 'ОТКАЗ: манифеста веса нет - сверять состав нечем, прогон не состоялся'
    exit 2
}
Chk 'записей в zip ровно столько, сколько в манифесте' $list.Count ([int]$w.files)
Chk 'упаковщик объявил entries_in_zip равным files' ([int]$w.entries_in_zip) ([int]$w.files)
# Группы раскладываются по префиксу архива, и префиксы вложенные (kit\serve и kit\serve\web,
# kit\strata_control дважды). Запись относится к САМОМУ ДЛИННОМУ подходящему префиксу - иначе
# статика web посчиталась бы и в serve, и в serve\web (двойной счёт красит здоровый архив).
$groups = @(@($w.web_payload.groups.PSObject.Properties) + @($w.vendor_payload.groups.PSObject.Properties))
$byPrefix = [ordered]@{}
foreach ($g in $groups) {
    $p = ($g.Value.archive -replace '\\', '/')
    $byPrefix[$p] = [int]$byPrefix[$p] + [int]$g.Value.files
}
$prefixes = @($byPrefix.Keys | Sort-Object { $_.Length } -Descending)
$seen = @{}
foreach ($e in $list) {
    foreach ($p in $prefixes) {
        if ($e.StartsWith($p + '/')) { $seen[$p] = 1 + [int]$seen[$p]; break }
    }
}
foreach ($p in $byPrefix.Keys) {
    Chk ("записей под '{0}' по манифесту ({1})" -f $p, $byPrefix[$p]) ([int]$seen[$p]) ([int]$byPrefix[$p])
}
foreach ($p in @('kit/serve/server.py', 'kit/serve/web/index.html', 'kit/serve/chat_template.jinja',
                 'kit/tools/strata_tokenizer.py', 'kit/runtime/python/python.exe',
                 'bin/llama-server.exe', 'bin/llama-server-impl.dll', 'bin/strata-q36.exe',
                 'kit/start.ps1', 'START.bat')) {
    Chk "в архиве есть $p" ([bool]($list -contains $p)) $true
}
$srvPy = @($list | Where-Object { $_ -like 'kit/serve/*' -and $_ -like '*.py' })
$webFiles = @($list | Where-Object { $_ -like 'kit/serve/web/*' -and $_ -notlike '*/' })
$venFiles = @($list | Where-Object { $_ -like 'kit/vendor/*' -and $_ -notlike '*/' })
$gguf = @($list | Where-Object { $_ -like '*.gguf' })
Chk 'моделей (*.gguf) в архиве нет' $gguf.Count 0
Write-Host ("  kit\serve\*.py: {0} | serve\web: {1} | kit\vendor: {2}" -f $srvPy.Count, $webFiles.Count, $venFiles.Count)
Chk 'веб-статика едет не одним файлом' ($webFiles.Count -ge 50) $true
Chk 'вендор по ABI-каталогам (cp3*)' `
    (@($venFiles | Where-Object { $_ -match 'kit/vendor/cp3[0-9]{2}/' }).Count -gt 0) $true

# ------------------------------------------------ 5. распаковка и импорт без PYTHONPATH
Step '5. распаковка и проба импорта БЕЗ PYTHONPATH'
$unpack = Join-Path $Work 'unpacked'
New-Item -ItemType Directory -Force -Path $unpack | Out-Null
$rcTar = Run $TARW @('-x', '-f', $zip, '-C', $unpack) (Join-Path $Work 'tar')
Chk 'rc(bsdtar -x)' $rcTar 0
# Корень архива - сам комплект: в списке записей лежат 'kit/...', 'bin/...', 'START.bat' без
# обёртки 'gpu-infer-kit/' (срез 14.11: 1143 записи, ноль с таким префиксом). Прежний путь
# unpacked\gpu-infer-kit не существовал, из-за чего шаги 5-8 краснели все до единого - приёмка
# рапортовала «комплект не работает» там, где не работала сама приёмка.
$root = $unpack
Chk 'корень распакованного комплекта' (Test-Path -LiteralPath (Join-Path $root 'kit\start.ps1')) $true
$pyKit = Join-Path $root 'kit\runtime\python\python.exe'
Chk 'комплектный интерпретатор на месте' (Test-Path -LiteralPath $pyKit) $true
$pths = @(Get-ChildItem -LiteralPath (Split-Path -Parent $pyKit) -File -Force |
          Where-Object { $_.Name -like '*._pth' })
Write-Host ("  файлов ._pth рядом с python.exe: {0} {1}" -f $pths.Count, (($pths | ForEach-Object { $_.Name }) -join ', '))
if ($pths.Count) {
    foreach ($l in @(Get-Content -LiteralPath $pths[0].FullName -ErrorAction SilentlyContinue)) {
        Write-Host ("    ._pth | {0}" -f $l)
    }
}
if ($env:PYTHONPATH) { Remove-Item -LiteralPath 'Env:PYTHONPATH' -ErrorAction SilentlyContinue }
Chk 'PYTHONPATH снят перед пробой' ($null -eq $env:PYTHONPATH -or $env:PYTHONPATH -eq '') $true
$impRc = Run $pyKit @('-c', "import sys, jinja2, regex, markupsafe; print('ABI %d' % (sys.version_info[0]*10+sys.version_info[1])); print(sys.path)") `
                    (Join-Path $Work 'import')
Chk 'импорт jinja2/regex/markupsafe БЕЗ PYTHONPATH' $impRc 0
foreach ($l in @(Get-Content "$($Work)\import.out", "$($Work)\import.err" -ErrorAction SilentlyContinue)) {
    if ($l) { Write-Host ("    python | {0}" -f $l.Trim()) }
}

# --------------------------------------------------- 6. штатная точка входа комплекта
Step '6. kit\start.ps1 -Engine strata -DryRun в Windows PowerShell 5.1'
$strataJson = Join-Path $root 'kit\run\strata.json'
if (Test-Path -LiteralPath $strataJson) { Remove-Item -LiteralPath $strataJson -Force }
$rcStart = Run $PS51 @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $root 'kit\start.ps1'),
                       $Model, '-Engine', 'strata', '-Yes', '-DryRun', '-NoBrowser') (Join-Path $Work 'start')
Write-Host ("  rc(start.ps1 -DryRun) = {0}" -f $rcStart)
Show (Join-Path $Work 'start') 'Конфиг движка записан|строка запуска|Запуск|PYTHONPATH|ОТКАЗ|FAIL|ПРЕДУПРЕЖДЕНИЕ' 18 | Out-Null
Chk 'run\strata.json записан стартером' (Test-Path -LiteralPath $strataJson) $true
if (Test-Path -LiteralPath $strataJson) {
    $cfgTxt = Get-Content -LiteralPath $strataJson -Raw
    $cfg = $null
    $cfgErr = ''
    try { $cfg = $cfgTxt | ConvertFrom-Json } catch { $cfgErr = $_.Exception.Message }
    Chk 'run\strata.json читается как JSON' ($null -ne $cfg -and $cfgErr -eq '') $true
    if ($cfgErr) { Write-Host "      | битый JSON: $cfgErr" }
    foreach ($k in @('cwd', 'tokenizer')) {
        Chk "run\strata.json содержит '$k'" (@($cfg.PSObject.Properties.Name) -contains $k) $true
    }
    Write-Host ("  config.cwd={0}" -f $cfg.cwd)
    Write-Host ("  config.tokenizer={0}" -f $cfg.tokenizer)
}
$launchLine = @(Get-Content "$($Work)\start.out" -ErrorAction SilentlyContinue |
                Where-Object { $_ -match 'serve/server\.py|serve\\server\.py' })
Chk 'строка запуска ведёт на serve\server.py (а не на strata-q36.exe)' ($launchLine.Count -gt 0) $true

# --------------------------------------------- 7. экстракция токенизатора (идемпотентность)
Step '7. tools\strata_tokenizer.py: два прогона подряд'
$tok = Join-Path $Work 'tok'
New-Item -ItemType Directory -Force -Path $tok | Out-Null
$tool = Join-Path $root 'kit\tools\strata_tokenizer.py'
Chk 'носитель экстрактора в комплекте' (Test-Path -LiteralPath $tool) $true
Chk "носитель токенизатора на месте: $TokModel" (Test-Path -LiteralPath $TokModel -PathType Leaf) $true
$rcTok1 = Run $pyKit @($tool, '--gguf', $TokModel, '--out', $tok) (Join-Path $Work 'tok1')
# Причина красноты снимается ДО утверждений: экстрактор требует tokenizer.ggml.tokens И
# tokenizer.ggml.merges (strata_tokenizer.py:191-194) и на фикстуре без них падает законным
# ValueError. Замер 14.11: E:\tmp\stories260K.gguf даёт ровно rc=1 «GGUF is missing
# tokenizer.ggml.merges» - это непригодная фикстура, а не дефект комплекта, и прежний шаг 7
# краснел по этой причине, а идемпотентность рядом оставалась зелёной ложно (-1 Б == -1 Б).
$tokErr1 = (Get-Content "$($Work)\tok1.err" -Raw -ErrorAction SilentlyContinue) -replace '\s+', ' '
if ($tokErr1 -match 'missing tokenizer\.ggml') {
    Chk 'фикстура -TokModel несёт GGUF-токенизатор (иначе шаг нечем мерить)' $false $true
    Write-Host ("  ОТКАЗ: фикстура {0} не несёт токенизатора - править -TokModel, а не принимать" -f $TokModel)
    Write-Host ("          это за дефект комплекта; вывод экстрактора: {0}" -f $tokErr1.Trim())
    exit 1
}
Chk 'rc(экстракция, прогон 1)' $rcTok1 0
$vocab = $null
foreach ($c in @((Join-Path $tok 'tokenizer\vocab.json'), (Join-Path $tok 'vocab.json'))) {
    if (Test-Path -LiteralPath $c) { $vocab = $c; break }
}
Chk 'после экстракции есть vocab.json' ($null -ne $vocab) $true
if (-not $vocab) {
    Write-Host '  ОТКАЗ: vocab.json нет - идемпотентность нечем мерить, прогон 2 не запускается'
    exit 1
}
$v1 = (Get-Item -LiteralPath $vocab).Length
Chk 'vocab.json непустой (пустой файл делает сверку хэша пустой проверкой)' ($v1 -gt 0) $true
$h1 = (Get-FileHash -LiteralPath $vocab -Algorithm SHA256).Hash
$s1 = @((Get-Content "$($Work)\tok1.out" -ErrorAction SilentlyContinue) |
       Where-Object { $_ -match 'vocab \d+, merges \d+' })
Chk 'экстрактор печатает сводку vocab/merges' ($s1.Count -gt 0) $true
Write-Host ("  vocab.json: {0} Б, SHA256 {1}" -f $v1, $h1)
Write-Host ("  сводка прогона 1: {0}" -f (($s1 | ForEach-Object { $_.Trim() }) -join ' | '))
$rcTok2 = Run $pyKit @($tool, '--gguf', $TokModel, '--out', $tok) (Join-Path $Work 'tok2')
Chk 'rc(экстракция, прогон 2 - повтор без сетевой работы)' $rcTok2 0
$v2 = (Get-Item -LiteralPath $vocab).Length
$h2 = (Get-FileHash -LiteralPath $vocab -Algorithm SHA256).Hash
$s2 = @((Get-Content "$($Work)\tok2.out" -ErrorAction SilentlyContinue) |
        Where-Object { $_ -match 'vocab \d+, merges \d+' })
Write-Host ("  vocab.json после 2-го прогона: {0} Б, SHA256 {1}" -f $v2, $h2)
Chk 'идемпотентно: SHA256 vocab.json совпал после второго прогона' $h2 $h1
Chk 'идемпотентно: сводка vocab/merges не изменилась' `
    ((($s2 | ForEach-Object { $_.Trim() }) -join ' | ') -eq (($s1 | ForEach-Object { $_.Trim() }) -join ' | ')) $true

# ------------------------------------------------------ 8. жизнь морды: smoke_kit
if ($SkipSmoke) {
    Step '8. smoke_kit - ПРОПУЩЕН флагом -SkipSmoke'
    Write-Host '  NOT MEASURED: ноги живого HTTP в этом прогоне не мерялись'
} else {
    Step '8. smoke_kit.ps1 на распакованном комплекте'
    $rcSmoke = Run 'pwsh' @('-NoProfile', '-NonInteractive', '-File', $Smoke, '-KitDir', $root,
                            '-Model', $Model, '-Strata', 'auto', '-WaitSec', [string]$WaitSec,
                            '-PortStart', [string]$PortStart, '-WorkDir', (Join-Path $Work 'smoke'),
                            '-KeepLogs') (Join-Path $Work 'smoke')
    Write-Host ("  rc(smoke_kit) = {0}" -f $rcSmoke)
    Show (Join-Path $Work 'smoke') 'ИСХОД|llama-нога|Страта-нога|ГОТОВ|умер|таймаут|NOT MEASURED|GET /|/props|код' 40 | Out-Null
    $sm = @(Get-Content "$($Work)\smoke.out", "$($Work)\smoke.err" -ErrorAction SilentlyContinue)
    $llamaReady = @($sm | Where-Object { $_ -match 'llama-нога' } | Where-Object { $_ -match 'ГОТОВ' }).Count
    $strataReady = @($sm | Where-Object { $_ -match 'Страта-нога' } | Where-Object { $_ -match 'ГОТОВ' }).Count
    Write-Host ("  llama ГОТОВ строк: {0} | Страта ГОТОВ строк: {1}" -f $llamaReady, $strataReady)
    Chk 'обе ноги объявлены исходами (пустой вывод = мера не состоялась)' `
        (@($sm | Where-Object { $_ -match 'ИСХОД' }).Count -ge 2) $true
    Chk 'llama-нога поднялась и отдала встроенный UI' ([bool]$llamaReady) $true
    Chk 'Страта-нога поднялась и отдала страницу из бандла' ([bool]$strataReady) $true
    Chk 'rc(smoke_kit) зелёный' $rcSmoke 0
}

# ------------------------------------------- 9. саботаж на зеркале настоящих исходников
Step '9. зеркало исходников для саботажа'
$mirror = Join-Path $Work 'mirror\engine'
$tot = 0
foreach ($d in @('serve', 'tools', 'strata_control', 'strata_cli', 'packaging')) {
    $n = Link-Tree (Join-Path $Repo $d) (Join-Path $mirror $d) @('__pycache__', '.git', 'node_modules')
    Write-Host ("  зеркало {0,-16} {1} файлов" -f $d, $n)
    if ($n -lt 0) { Write-Host "ОТКАЗ: нет каталога $d в репозитории - саботаж нечем мерить"; exit 2 }
    $tot += $n
}
Chk 'зеркало исходников непустое' ($tot -gt 100) $true
Chk 'в зеркале есть serve\web\index.html' `
    (Test-Path -LiteralPath (Join-Path $mirror 'serve\web\index.html')) $true
Chk 'в зеркале есть serve\frontend.py' `
    (Test-Path -LiteralPath (Join-Path $mirror 'serve\frontend.py')) $true

function Run-TextGate([string]$tag, [string]$repoRoot) {
    return (Run 'pwsh' @('-NoProfile', '-NonInteractive', '-File', $Pack, '-TextGate',
                         '-RepoSrc', $repoRoot, '-KitSrc', (Join-Path $repoRoot 'packaging\kit')) `
                (Join-Path $Work ("gate-$tag")))
}

# Контроль: чистое зеркало обязано быть зелёным. Без него красное в саботаже объясняется
# самим зеркалом (кривой перенос, отсутствующий packaging), а не удалённым файлом.
$rcCtl = Run-TextGate 'clean' $mirror
Chk 'rc(-TextGate) по чистому зеркалу' $rcCtl 0
Show (Join-Path $Work 'gate-clean') 'замыкание|ОТКАЗ' 6 | Out-Null

Step '9a. саботаж: убираю serve\web\index.html'
Remove-Item -LiteralPath (Join-Path $mirror 'serve\web\index.html') -Force
$rcSabA = Run-TextGate 'sab-a' $mirror
Chk 'rc(-TextGate) без index.html обязан быть красным' ($rcSabA -ne 0) $true
$hitsA = @(Get-Content "$($Work)\gate-sab-a.out", "$($Work)\gate-sab-a.err" -ErrorAction SilentlyContinue |
           Where-Object { $_ -match 'index\.html' })
Chk 'отказ называет index.html по имени' ($hitsA.Count -gt 0) $true
foreach ($x in $hitsA | Select-Object -First 3) { Write-Host ("      | {0}" -f $x.Trim()) }
New-Item -ItemType HardLink -Path (Join-Path $mirror 'serve\web\index.html') `
         -Target (Join-Path $Repo 'serve\web\index.html') -ErrorAction SilentlyContinue | Out-Null
Chk 'index.html возвращён в зеркало' (Test-Path -LiteralPath (Join-Path $mirror 'serve\web\index.html')) $true

Step '9b. саботаж: убираю serve\frontend.py'
Remove-Item -LiteralPath (Join-Path $mirror 'serve\frontend.py') -Force
$rcSabB = Run-TextGate 'sab-b' $mirror
Chk 'rc(-TextGate) без frontend.py обязан быть красным' ($rcSabB -ne 0) $true
$hitsB = @(Get-Content "$($Work)\gate-sab-b.out", "$($Work)\gate-sab-b.err" -ErrorAction SilentlyContinue |
           Where-Object { $_ -match 'frontend\.py' })
Chk 'отказ называет frontend.py по имени' ($hitsB.Count -gt 0) $true
foreach ($x in $hitsB | Select-Object -First 3) { Write-Host ("      | {0}" -f $x.Trim()) }

# ------------------------------------------------------------------- сводка
Step 'сводка'
Write-Host ("  ok={0} bad={1} | {2:n1} мин" -f $script:ok, $script:bad, $sw.Elapsed.TotalMinutes)
Write-Host ("  архив: {0} ({1:N0} Б)" -f $zip, (Get-Item -LiteralPath $zip).Length)
if ($script:bad) { exit 1 }
exit 0
