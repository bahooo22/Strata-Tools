#Requires -Version 7.0
<#
.SYNOPSIS
    Зонд 2 (Страта-нога): живая приёмка веб-морды портативного комплекта gpu-infer-kit.

.DESCRIPTION
    Веб-морду Страты держит НЕ strata-q36.exe, а питоновский serve\server.py: он поднимает
    HTTP-сервер сам и запускает движок подпроцессом со своим режимом --serve
    (первичник - C:\Projects\Strata-3060Ti\engine\packaging\kit\recommend.py:134-141 и
    C:\Projects\Strata-3060Ti\engine\serve\server.py:1230). Без него бинарник HTTP не отдаёт
    вообще, поэтому «архив открывается, а страницы нет» - ровно тот дефект, который нашли на
    чужой машине с RTX 5080 (C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\pack_kit.ps1:87-89).

    Рабочий набор аргументов взят из обёрток стенда, а не выдуман:
      C:\Projects\Strata-3060Ti\harness\scripts\run_strata_chat.bat:24
          "%PY%" "%ENGINE%\serve\server.py" --engine strata --config "%CFG%" --port %PORT%
      C:\Projects\Strata-3060Ti\harness\scripts\live_strata.py:142-143
          python.exe -m serve.server --engine strata --config <tmp.json> --port <port>  (cwd = engine)
      C:\Projects\Strata-3060Ti\engine\packaging\kit\start.ps1:244-338 (Invoke-StrataSetup) и :479
          тело конфига = run\strata.json, пути в нём абсолютные, сервер стартует
          Start-Process с пересобранными args[0] (serve\server.py) и --config (run\strata.json).

    Что меряет зонд:
      1. входы (python, serve\server.py, конфиг, exe движка, .gguf, токенизатор, свободный порт);
      2. размеры входов в байтах - сервера, движка, модели, конфига, index.html;
      3. запуск сервера ИЗ ВРЕМЕННОЙ КОПИИ ДЕРЕВА (исходное дерево стенда только читается)
         и ожидание готовности по HTTP /health с различением трёх исходов:
         процесс умер / таймаут / готов;
      4. GET / и GET /index.html - код, Content-Type, наличие <!doctype html> или <html;
      5. файл состояния: ready-файл (--ready-file, serve\ready.py и server.py:10619-10632) и
         журнал движка (ключ "log" конфига, server.py:1199 и :1212);
      6. КОНТРОЛЬ САБОТАЖА: index.html переименовывается ТОЛЬКО во временной копии дерева, а
         в исходном дереве стенда не трогается ничего (проверяется хешем до и после).

    Раскладка копии повторяет обязательную: сервер вычисляет ROOT = parents[1] от
    serve\server.py (server.py:61) и кладёт в sys.path ROOT и ROOT\tools (server.py:62-63),
    поэтому копия строится как kit\: serve\ + tools\ + strata_control\ + strata_cli\
    (список доливки - C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\pack_kit.ps1:97-121).

    Коды выхода: 0 - всё зелёное и саботаж пойман; 1 - есть находки (морда не поднялась,
    страница не отдаётся, саботаж не пойман); 2 - прогон не состоялся (плохие входы, печатается
    [NOT MEASURED] с причиной).

.NOTES
    Ничего не удаляется из исходного дерева стенда; временная копия убирается в конце
    (-KeepTree оставляет её для разбора).
#>

[CmdletBinding()]
param(
    # Корень дерева стенда: от него зонд строит копию раскладки kit\.
    [string]$EngineRoot = 'C:\Projects\Strata-3060Ti\engine',
    # Профиль движка (JSON с ключами exe, args, cwd, tokenizer, model_name, log, env) -
    # именно его сервер читает через --config (server.py:10074, server.py:10178).
    [string]$ConfigPath = 'C:\Projects\Strata-3060Ti\harness\config\strata-hauhaucs-iq4xs-96k.json',
    [string]$Python = '',
    # Переопределения пути к движку и к модели (для приёмки архива, где bin\ и модель кладутся
    # отдельно): по умолчанию берутся из профиля.
    [string]$Exe = '',
    [string]$Model = '',
    # 0 = выбрать первый свободный из кандидатов (8082 - порт Страты по подбору,
    # C:\Projects\Strata-3060Ti\engine\packaging\kit\recommend.py:127).
    [int]$Port = 0,
    [int]$WaitSec = 300,
    [string]$WorkDir = '',
    [switch]$KeepTree,
    # Сохранить lazy_load профиля как есть (тогда HTTP появляется только после загрузки
    # весов: движок стартует на server.py:10360, а сокет поднимается на server.py:10588).
    # По умолчанию зонд ставит lazy_load = true, чтобы мерить именно морду, а не загрузку
    # модели, и ждать готовности по HTTP, а не минутами.
    [switch]$ResidentEngine
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$ic = [System.Globalization.CultureInfo]::InvariantCulture
$findings = [System.Collections.Generic.List[string]]::new()
$serverProc = $null
$treeRoot = ''
$origIndex = ''
$origHashBefore = ''
$origHashAfter = ''
$cleanupDone = $false

function Say([string]$text) { Write-Host $text }
function Step([string]$text) { Write-Host ''; Write-Host "== $text ==" }

function Not-Measured([string]$reason) {
    Write-Host ''
    Write-Host "[NOT MEASURED] $reason"
    Write-Host 'Прогон не состоялся: проверок морды не было, выход 2.'
    Invoke-Cleanup
    exit 2
}

function Found([string]$what) {
    $findings.Add($what)
    Write-Host "  НАХОДКА: $what"
}

function Format-Bytes([long]$b) {
    if ($b -lt 0) { return 'нет файла' }
    [string]::Format($ic, '{0:N0} Б = {1:N2} МиБ = {2:N3} ГиБ', $b, ($b / 1MB), ($b / 1GB))
}

function Get-Size([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return -1L }
    return (Get-Item -LiteralPath $path).Length
}

function Quote-Arg([string]$a) {
    if ($a -match '[\s"]') { return '"' + ($a -replace '"', '\"') + '"' }
    return $a
}

function Test-PortFree([int]$p) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $p)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) { $listener.Stop() }
    }
}

function Get-FileHash2([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return '(нет файла)' }
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}

# Ответ GET как данные, а не как исключение: пустой ответ (закрытое соединение) - тоже результат.
function Get-Http([string]$url) {
    $r = [pscustomobject]@{ Code = $null; ContentType = ''; Body = ''; Error = '' }
    try {
        $resp = Invoke-WebRequest -Uri $url -Method Get -TimeoutSec 25 -UseBasicParsing -SkipHttpErrorCheck
        $r.Code = $resp.StatusCode
        $r.ContentType = [string]$resp.Headers['Content-Type']
        $r.Body = if ($resp.Content -is [byte[]]) { [System.Text.Encoding]::UTF8.GetString($resp.Content) } else { [string]$resp.Content }
    } catch {
        $r.Error = $_.Exception.Message
    }
    return $r
}

# Пустая строка = страница отдаётся как HTML; иначе - чем именно она не является.
function Test-HtmlPage($resp) {
    if ($null -eq $resp.Code) { return "нет ответа: $($resp.Error)" }
    if ($resp.Code -ne 200) { return "код $($resp.Code)" }
    if ($resp.ContentType -notmatch 'text/html') { return "Content-Type '$($resp.ContentType)'" }
    if (($resp.Body -notmatch '(?is)<!doctype\s+html') -and ($resp.Body -notmatch '(?is)<html')) {
        return 'в теле нет ни <!doctype html>, ни <html>'
    }
    return ''
}

function Show-Tail([string]$path, [int]$lines, [string]$label) {
    $size = Get-Size $path
    if ($size -lt 0) { Write-Host "    (${label}: файла нет - $path)"; return }
    Write-Host ("    ({0}, {1}) - хвост {2}:" -f $label, (Format-Bytes $size), $lines)
    if ($size -eq 0) { Write-Host '      | (пусто)'; return }
    Get-Content -LiteralPath $path -Tail $lines -Encoding UTF8 | ForEach-Object { Write-Host "      | $_" }
}

function Invoke-Cleanup {
    if ($cleanupDone) { return }
    $script:cleanupDone = $true
    if ($serverProc) {
        try {
            # Дети сервера (strata-q36.exe --serve) снимаются первыми: Windows не умеет
            # послать Ctrl+Break чужому процессу, а TerminateProcess родителя оставляет
            # движок висеть на VRAM до следующего старта (server.py:1228 their cleanup
            # срабатывает только при следующем запуске).
            $kids = @(Get-CimInstance -ClassName Win32_Process -Filter "ParentProcessId = $($serverProc.Id)" -ErrorAction SilentlyContinue)
            foreach ($k in $kids) { Stop-Process -Id $k.ProcessId -Force -ErrorAction SilentlyContinue }
            if ($kids.Count -gt 0) { Write-Host "    children остановлено: $($kids.Count)" }
        } catch { Write-Host "    детей найти не вышло: $($_.Exception.Message)" }
        try {
            if (-not $serverProc.HasExited) {
                Stop-Process -Id $serverProc.Id -Force -ErrorAction Stop
                Write-Host "    сервер остановлен (TerminateProcess, pid $($serverProc.Id))."
            }
        } catch { Write-Host "    сервер не остановился: $($_.Exception.Message)" }
        Start-Sleep -Milliseconds 500
    }
    if ($treeRoot -and -not $KeepTree -and (Test-Path -LiteralPath $treeRoot)) {
        Remove-Item -LiteralPath $treeRoot -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "    временная копия дерева удалена: $treeRoot"
    } elseif ($treeRoot -and $KeepTree) {
        Write-Host "    временная копия дерева оставлена: $treeRoot"
    }
}

# --------------------------------------------------------------------------- входы
Step 'Входы'

if (-not $WorkDir) {
    $WorkDir = Join-Path $env:TEMP ('kit371-strata-' + [System.IO.Path]::GetRandomFileName().Replace('.', ''))
}
$run = Join-Path $WorkDir 'run'
New-Item -ItemType Directory -Path $run -Force | Out-Null

$EngineRoot = $EngineRoot.TrimEnd('\')   # относительные пути копии считаются от длины корня
$serverPy = Join-Path $EngineRoot 'serve\server.py'
if (-not (Test-Path -LiteralPath $serverPy -PathType Leaf)) {
    Not-Measured "нет файла сервера морды: $serverPy (раскладка обязательна: ROOT = parents[1] от serve\server.py, server.py:61)"
}
if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
    Not-Measured "нет профиля движка: $ConfigPath (без --config сервер отказывает: server.py:10293 «--engine strata needs --config»)"
}
if (-not $Python) { $Python = Join-Path $EngineRoot '.venv\Scripts\python.exe' }
$pyCmd = $Python
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $onPath = Get-Command python -ErrorAction SilentlyContinue
    if ($onPath) { $pyCmd = $onPath.Source } else { Not-Measured "нет python: $Python и в PATH его тоже нет - серверу нужны колёса jinja2, markupsafe и regex на верхнем уровне импортов" }
}

try {
    $cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    Not-Measured "профиль $ConfigPath не разбирается как JSON: $($_.Exception.Message)"
}
if (-not $cfg.exe -or -not $cfg.args) { Not-Measured "в профиле нет ключей exe или args: $ConfigPath" }

$engineExe = [string]$cfg.exe
if ($Exe) { $engineExe = $Exe }
if ($engineExe.StartsWith('component:')) {
    Not-Measured "профиль ссылается на пакет движка ($engineExe): зонд ссылку не разворачивает, дайте -Exe с путём к strata-q36.exe"
}
if (-not [System.IO.Path]::IsPathRooted($engineExe)) {
    # Сервер резолвит относительный exe от cfg["cwd"] (server.py:10353) - делаем ровно так же.
    $engineExe = [System.IO.Path]::GetFullPath((Join-Path ([string]$cfg.cwd) $engineExe))
}
if (-not (Test-Path -LiteralPath $engineExe -PathType Leaf)) {
    Not-Measured "нет бинарника движка: $engineExe (он идёт подпроцессом сервера, server.py:1230)"
}

# Модель в профиле - аргумент движка --native (проверьте по профилям harness\config\*.json).
$argList = @($cfg.args)
$modelIdx = -1
for ($i = 0; $i -lt $argList.Count; $i++) { if ([string]$argList[$i] -eq '--native') { $modelIdx = $i + 1; break } }
if ($Model) {
    $modelPath = $Model
    if ($modelIdx -lt 0) { Not-Measured "модель задана через -Model, но в профиле нет --native: некуда вставить" }
} else {
    if ($modelIdx -lt 0 -or $modelIdx -ge $argList.Count) {
        Not-Measured "в профиле $ConfigPath нет аргумента --native - непонятно, какую модель принимать"
    }
    $modelPath = [string]$argList[$modelIdx]
    if (-not [System.IO.Path]::IsPathRooted($modelPath)) {
        $modelPath = [System.IO.Path]::GetFullPath((Join-Path ([string]$cfg.cwd) $modelPath))
    }
}
if (-not (Test-Path -LiteralPath $modelPath -PathType Leaf)) {
    Not-Measured "нет файла модели: $modelPath (для приёмки Страта-ноги нужна настоящая .gguf, mock не считается)"
}

$tokenizerDir = if ($cfg.tokenizer) { [string]$cfg.tokenizer } else { Join-Path $EngineRoot 'pack\full\tokenizer' }
$vocabPath = Join-Path $tokenizerDir 'vocab.json'
if (-not (Test-Path -LiteralPath $vocabPath -PathType Leaf)) {
    Not-Measured "нет токенизатора ($vocabPath): сервер отказывает ещё до загрузки (server.py:10256-10257)"
}

if ($Port -le 0) {
    foreach ($cand in @(8082, 8095, 8123, 8187, 8243, 8311)) {
        if (Test-PortFree $cand) { $Port = $cand; break }
    }
    if ($Port -le 0) { Not-Measured 'все порты-кандидаты заняты (8082, 8095, 8123, 8187, 8243, 8311)' }
} elseif (-not (Test-PortFree $Port)) {
    Not-Measured "порт $Port занят: сервер проверил бы это сам (server.py:10247-10250) и отказался бы"
}

Say ("python     : {0}" -f $pyCmd)
Say ("сервер     : {0}" -f $serverPy)
Say ("профиль    : {0}" -f $ConfigPath)
Say ("движок     : {0}" -f $engineExe)
Say ("модель     : {0}" -f $modelPath)
Say ("токенизатор: {0}" -f $tokenizerDir)
Say ("порт       : {0}" -f $Port)
Say ("профильная задержка старта: lazy_load={0} (в профиле)" -f ([string]$cfg.lazy_load))

# --------------------------------------------------------------------------- меры входов
Step 'Размеры входов (что именно меряется - подписано)'
$sizeServer = Get-Size $serverPy
$sizeExe = Get-Size $engineExe
$sizeModel = Get-Size $modelPath
$sizeCfg = Get-Size $ConfigPath
$origIndex = Join-Path $EngineRoot 'serve\web\index.html'
$sizeIndex = Get-Size $origIndex
Say ("  меряю файл сервера морды serve\server.py        : {0}" -f (Format-Bytes $sizeServer))
Say ("  меряю бинарник движка strata-q36.exe            : {0}" -f (Format-Bytes $sizeExe))
Say ("  меряю файл модели (.gguf)                       : {0}" -f (Format-Bytes $sizeModel))
Say ("  меряю профиль движка (--config)                 : {0}" -f (Format-Bytes $sizeCfg))
Say ("  меряю страницу serve\web\index.html в стенде    : {0}" -f (Format-Bytes $sizeIndex))
$webFiles = @(Get-ChildItem -LiteralPath (Join-Path $EngineRoot 'serve\web') -File -Recurse -ErrorAction SilentlyContinue)
$webBytes = 0L
foreach ($f in $webFiles) { $webBytes += $f.Length }
Say ("  меряю всю статику serve\web ({0} файлов)     : {1}" -f $webFiles.Count, (Format-Bytes $webBytes))
if ($sizeIndex -lt 0) { Not-Measured "в стенде нет serve\web\index.html - морде отдавать нечего" }
$origHashBefore = Get-FileHash2 $origIndex

# --------------------------------------------------------------------------- копия дерева
Step 'Копия дерева под раскладку комплекта (саботаж будет только в ней)'
# Состав повторяет доливайку архива: pack_kit.ps1:97-121 (serve\*.py без тестов, serve\web\**,
# strata_control\*, strata_cli\**, tools\strata_tokenizer.py + gguf_reader.py). Копируем шире,
# чем минимум архива: лишнее не ломает проверку, а нехватка сломала бы приёмку на ровном месте.
$treeRoot = Join-Path $WorkDir 'tree'
$copyPlan = @(
    @{ src = (Join-Path $EngineRoot 'serve'); dst = $treeRoot },
    @{ src = (Join-Path $EngineRoot 'tools'); dst = $treeRoot },
    @{ src = (Join-Path $EngineRoot 'strata_control'); dst = $treeRoot },
    @{ src = (Join-Path $EngineRoot 'strata_cli'); dst = $treeRoot }
)
foreach ($p in $copyPlan) {
    if (-not (Test-Path -LiteralPath $p.src)) { Not-Measured "в дереве стенда нет $((Split-Path -Leaf $p.src)) - копия раскладки невозможна" }
}
$copied = 0
foreach ($p in $copyPlan) {
    $files = Get-ChildItem -LiteralPath $p.src -File -Recurse | Where-Object {
        ($_.Extension -ne '.pyc') -and ($_.Name -notlike 'test_*') -and ($_.Name -ne 'mcp_fake_server.py') -and
        ($_.FullName -notmatch '\\__pycache__\\') -and ($_.FullName -notmatch '\\serve\\fixtures\\') }
    foreach ($f in $files) {
        # Относительный путь считаем от корня дерева: иначе serve\, tools\ и strata_control\
        # слились бы в один каталог и ROOT = parents[1] от server.py перестал бы быть ROOT.
        $rel = $f.FullName.Substring($EngineRoot.Length).TrimStart('\')
        $dstFile = Join-Path $p.dst $rel
        $dstDir = Split-Path -Parent $dstFile
        if (-not (Test-Path -LiteralPath $dstDir)) { New-Item -ItemType Directory -Path $dstDir -Force | Out-Null }
        Copy-Item -LiteralPath $f.FullName -Destination $dstFile -Force
        $copied++
    }
}
Say "  скопировано файлов: $copied"
$treeServer = Join-Path $treeRoot 'serve\server.py'
$treeIndex = Join-Path $treeRoot 'serve\web\index.html'
if (-not (Test-Path -LiteralPath $treeServer -PathType Leaf)) { Not-Measured "копия дерева не собралась: нет $treeServer" }
if (-not (Test-Path -LiteralPath $treeIndex -PathType Leaf)) { Not-Measured "копия дерева не собралась: нет $treeIndex (именно её читает server.py:8245)" }

# Замыкание импортов проверяется ДО запуска GPU: дешевле, чем гадать по молчаливому таймауту.
# Область Continue: под Stop чужая stderr-строка превращается в terminating NativeCommandError
# и обрывает прогон без причины (тот же приём описан в start.ps1:100-103).
$eapSave = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$importCheck = & $pyCmd -c "import sys; sys.path.insert(0, r'$treeRoot'); sys.path.insert(1, r'$treeRoot\tools'); import serve.server; print('ok')" 2>&1
$importRc = $LASTEXITCODE
$ErrorActionPreference = $eapSave
if ($importRc -ne 0) {
    Write-Host '  вывод проверки импортов:'
    foreach ($line in @($importCheck | Select-Object -Last 12)) { Write-Host "      | $line" }
    Not-Measured "копия дерева не импортируется (serve.server): раскладка неполная или колёс нет у этого python"
}
Say '  замыкание импортов serve.server в копии - ok'

# --------------------------------------------------------------------------- конфиг прогона
Step 'Тело run\strata.json для прогона'
$cfgOut = Join-Path $run 'strata.json'
$engineLog = Join-Path $run 'strata-server.log'
$readyJson = Join-Path $run 'ready.json'
$serverOut = Join-Path $run 'server.log'
$serverErr = Join-Path $run 'server.err.log'

# Ключевые переопределения - и каждая строчка объяснена кодом:
#   host/port  - чтобы не зависеть от того, что записано в профиле стенда (server.py:10222);
#   log        - журнал движка пишем в свою папку (server.py:1199, :1212);
#   api_key    - снимаем: --no-api-key НЕ стирает ключ из конфига или из $STRATA_API_KEY,
#                он только запрещает предупреждение (server.py:10238 и :10476);
#   lazy_load  - включаем: HTTP-сокет поднимается ПОСЛЕ старта движка (движок - server.py:10360,
#                сервер - server.py:10588), поэтому без ленивой загрузки ждать пришлось бы
#                минуты загрузки весов, а не готовности морды.
$cfg | Add-Member -NotePropertyName host -NotePropertyValue '127.0.0.1' -Force
$cfg | Add-Member -NotePropertyName port -NotePropertyValue $Port -Force
$cfg | Add-Member -NotePropertyName log -NotePropertyValue $engineLog -Force
$cfg | Add-Member -NotePropertyName tokenizer -NotePropertyValue ([System.IO.Path]::GetFullPath($tokenizerDir)) -Force
if ($Model -and $modelIdx -ge 0) { $argList[$modelIdx] = [System.IO.Path]::GetFullPath($Model) }
$cfg | Add-Member -NotePropertyName args -NotePropertyValue $argList -Force
$cfg | Add-Member -NotePropertyName exe -NotePropertyValue $engineExe -Force
if (-not $ResidentEngine) { $cfg | Add-Member -NotePropertyName lazy_load -NotePropertyValue $true -Force }
foreach ($drop in @('api_key', 'telemetry_read_key', 'allowed_hosts')) {
    if ($cfg.PSObject.Properties.Name -contains $drop) { $cfg.PSObject.Properties.Remove($drop) }
}
$json = $cfg | ConvertTo-Json -Depth 12
[System.IO.File]::WriteAllText($cfgOut, $json, (New-Object System.Text.UTF8Encoding($false)))
# ConvertTo-Json сворачивает одноэлементный массив в скаляр (тот же дефект ловил pack_kit.ps1:269):
# проверяем_round-trip, иначе сервер получил бы args не списком и упал бы по своей вине зонда.
$back = Get-Content -LiteralPath $cfgOut -Raw -Encoding UTF8 | ConvertFrom-Json
$backArgs = @($back.args)
if ($backArgs.Count -ne $argList.Count) {
    Not-Measured "прогонный конфиг испорчен сериализацией: args было $($argList.Count), стало $($backArgs.Count)"
}
$modelOut = if ($modelIdx -ge 0) { [string]$backArgs[$modelIdx] } else { $modelPath }
Say "  записан конфиг прогона: $cfgOut ($(Format-Bytes (Get-Size $cfgOut)))"
Say "  модель в нём: $modelOut"
Say "  журнал движка: $engineLog"
Say "  ready-файл: $readyJson"
Say ("  lazy_load прогона: {0}" -f ([string]$back.lazy_load))

# --------------------------------------------------------------------------- запуск
Step 'Запуск сервера морды'
# Пустой $env:STRATA_API_KEY сервер считает ошибкой и выйдет с кодом 2 (server.py:10233-10236),
# ненулевой - включит ключ на /props и /v1 (server.py:10467): убираем переменную совсем.
foreach ($v in @('STRATA_API_KEY', 'STRATA_TELEMETRY_KEY')) {
    if (Test-Path -LiteralPath "Env:$v") { Remove-Item -LiteralPath "Env:$v" -ErrorAction SilentlyContinue }
}
# start.ps1:151-153: без UTF-8 в потоке вывода кириллица из сервера приходит шумом.
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

# Флаг --offline НЕ передаётся: сервер отказывает с ним профилям, у которых есть before_load
# или MCP (server.py:10275-10280 «--offline requires MCP servers and before_load commands to be
# disabled in this profile»), а в профилях стенда before_load есть (гейт RAM).
$cmdArgs = @((Quote-Arg $treeServer), '--engine', 'strata', '--config', (Quote-Arg $cfgOut),
             '--host', '127.0.0.1', '--port', ([string]$Port), '--no-api-key',
             '--ready-file', (Quote-Arg $readyJson))
$argLine = ($cmdArgs -join ' ')
Say "  команда: $pyCmd $argLine"

$serverProc = Start-Process -FilePath $pyCmd -ArgumentList $argLine -NoNewWindow -PassThru `
    -WorkingDirectory $treeRoot -RedirectStandardOutput $serverOut -RedirectStandardError $serverErr
# start.ps1:50-59: без EnableRaisingEvents ExitCode у Start-Process без -Wait остаётся пустым.
$serverProc.EnableRaisingEvents = $true
Say "  pid сервера: $($serverProc.Id)"

# --------------------------------------------------------------------------- ожидание готовности
Step "Ожидание готовности по HTTP (лимит $WaitSec с)"
$healthUrl = "http://127.0.0.1:$Port/health"
$deadline = (Get-Date).AddSeconds($WaitSec)
$ready = $false
$procDied = $false
$polls = 0
while ((Get-Date) -lt $deadline) {
    if ($serverProc.HasExited) { $procDied = $true; break }
    $polls++
    $tryHealth = Get-Http $healthUrl
    if ($tryHealth.Code -eq 200) { $ready = $true; break }
    Start-Sleep -Seconds 2
}

if ($procDied) {
    $codeExit = $null
    try { $codeExit = $serverProc.ExitCode } catch { }
    Say ("  ИСХОД: процесс сервера умер (код выхода: {0}), попыток HTTP: {1}" -f $(if ($null -eq $codeExit) { 'неизвестен' } else { $codeExit }), $polls)
    Show-Tail $serverErr 25 'stderr сервера'
    Show-Tail $serverOut 25 'stdout сервера'
    Show-Tail $engineLog 25 'журнал движка'
    Found 'сервер морды завершился, не подняв HTTP - страницы нет'
    Invoke-Cleanup
    exit 1
}
if (-not $ready) {
    Say ("  ИСХОД: таймаут {0} с, процесс жив, попыток HTTP: {1}" -f $WaitSec, $polls)
    Show-Tail $serverErr 15 'stderr сервера'
    Show-Tail $serverOut 40 'stdout сервера'
    Found "порт $Port не ответил по /health за $WaitSec с (процесс жив - см. хвост stdout)"
    Invoke-Cleanup
    exit 1
}
Say "  ИСХОД: готов с попытки $polls (/health отвечает 200)"

# --------------------------------------------------------------------------- страница
Step 'GET / и GET /index.html'
$rootResp = Get-Http "http://127.0.0.1:$Port/"
$rootProblem = Test-HtmlPage $rootResp
if ($rootProblem) {
    Found "GET / не отдаёт HTML: $rootProblem"
    Say "  GET /            : ПРОБЛЕМА - $rootProblem"
} else {
    Say ("  GET /            : 200, {0}, тело {1} Б, есть <!doctype html>: {2}" -f $rootResp.ContentType, $rootResp.Body.Length, ($rootResp.Body -match '(?is)<!doctype\s+html'))
}
# Отдельная мера, а не догадка: сервер нормализует путь как self.path.split('?')[0].rstrip('/')
# (server.py:7952) и сравнивает его с пустой строкой (server.py:8245), поэтому /index.html в
# его реестре маршрутов нет вообще - проверка обязана это показать, а не скрыть.
$idxResp = Get-Http "http://127.0.0.1:$Port/index.html"
$idxProblem = Test-HtmlPage $idxResp
if ($idxProblem) {
    Say "  GET /index.html  : НЕ страница ($idxProblem) - маршрут в server.py отсутствует"
    if ($idxResp.Code -ne $null -and $idxResp.Code -eq 404) {
        Found 'GET /index.html отвечает не HTML, а 404: страница отдаётся только по / (server.py:8245); клиент, ведущий человека на /index.html, получит JSON-ошибку'
    } else {
        Found "GET /index.html: $idxProblem"
    }
} else {
    Say '  GET /index.html  : 200, HTML'
}

Step 'Признаки готовности помимо страницы'
foreach ($probe in @('/health', '/props', '/slots', '/v1/models')) {
    $r = Get-Http ("http://127.0.0.1:{0}{1}" -f $Port, $probe)
    $note = ''
    if ($null -eq $r.Code) { $note = "нет ответа: $($r.Error)" }
    elseif ($r.Code -eq 401) { $note = 'закрыт ключом (значит API-ключ всё-таки действует)' }
    else { $note = "$($r.ContentType), $($r.Body.Length) Б" }
    Say ("  GET {0,-12}: код {1} - {2}" -f $probe, $(if ($null -eq $r.Code) { '-' } else { $r.Code }), $note)
    if ($probe -eq '/props' -and $r.Code -eq 401) { Found 'GET /props требует ключ, хотя зонд снял api_key и дал --no-api-key' }
    if ($probe -eq '/health' -and $r.Code -eq 200) {
        try {
            $hj = $r.Body | ConvertFrom-Json
            Say ("      health: service={0}, model={1}, loaded={2}, max_context={3}, api_key={4}" -f $hj.service, $hj.model, $hj.loaded, $hj.max_context, $hj.api_key)
        } catch { Say "      health разбирать не стали: $($_.Exception.Message)" }
    }
    if ($probe -eq '/props' -and $r.Code -eq 200) {
        try {
            $pj = $r.Body | ConvertFrom-Json
            Say ("      props: model_alias={0}, n_ctx={1}, model_path={2}" -f $pj.model_alias, $pj.default_generation_settings.n_ctx, $pj.model_path)
        } catch { Say "      props разбирать не стали: $($_.Exception.Message)" }
    }
}
# Тело страницы должно быть именно мордой, а не пустой заглушкой: ищем её собственные файлы.
if (-not $rootProblem) {
    # Ссылки в index.html относительные ("web/app.css", "web/app.js"), поэтому проверяем
    # хвост имени, а не путь от корня: зашить слэш - значит получить красвую находку на ровном месте.
    $refs = 0
    foreach ($needle in @('web/app.js', 'web/app.css')) { if ($rootResp.Body -match [regex]::Escape($needle)) { $refs++ } }
    Say ("  в теле / есть ссылки на app.js и app.css: {0} из 2" -f $refs)
    if ($refs -lt 2) { Found 'в теле / нет ссылок на /web/app.js и /web/app.css - страница не похожа на морду' }
    $asset = Get-Http "http://127.0.0.1:$Port/web/app.css"
    Say ("  GET /web/app.css: код {0}, {1}" -f $(if ($null -eq $asset.Code) { '-' } else { $asset.Code }), $asset.ContentType)
    if ($asset.Code -ne 200) { Found 'GET /web/app.css не отдал стили - страница морды не соберётся в браузере' }
}

# --------------------------------------------------------------------------- состояние
Step 'Файлы состояния движка'
# Первичник по коду: ready-файл пишет сам сервер, когда API привязан и состояние модели известно
# (server.py:10619-10632, serve\ready.py:publish), поэтому он обязателен к проверке.
$readySize = Get-Size $readyJson
if ($readySize -lt 0) {
    Found "ready-файл не появился: $readyJson (--ready-file публикуется на server.py:10630 - значит сервер до этой строки не дошёл)"
} else {
    Say "  ready-файл: $readyJson ($(Format-Bytes $readySize))"
    try {
        $rj = Get-Content -LiteralPath $readyJson -Raw -Encoding UTF8 | ConvertFrom-Json
        Say ("      api_url={0} bound_port={1} model_id={2} model_state={3} api_state={4}" -f $rj.api_url, $rj.bound_port, $rj.model_id, $rj.model_state, $rj.api_state)
        Say ("      instance_id={0} pid={1} schema_version={2}" -f $rj.instance_id, $rj.pid, $rj.schema_version)
        if ($rj.pid -ne $serverProc.Id) { Found "pid в ready-файле ($($rj.pid)) не равен pid запущенного сервера ($($serverProc.Id))" }
        if ($rj.bound_port -ne $Port) { Found "bound_port в ready-файле ($($rj.bound_port)) не равен запрошенному ($Port)" }
    } catch { Found "ready-файл не разбирается как JSON: $($_.Exception.Message)" }
}
# Журнал движка (ключ "log" профиля): файл открывает на запись сам StrataEngine (server.py:1199)
# и пишет в него строку старта движка (server.py:1212). При lazy_load процесс движка поднимается
# только с первым запросом (server.py:1196-1197), поэтому отсутствие файла на этом зонде -
# следствие кода, а не находка; проверяем его наличие только в -ResidentEngine.
$logSize = Get-Size $engineLog
if ($logSize -ge 0) {
    Say "  журнал движка: $engineLog ($(Format-Bytes $logSize))"
    Show-Tail $engineLog 8 'последние строки журнала движка'
} elseif ($ResidentEngine) {
    Found "при -ResidentEngine журнал движка не создан: $engineLog (StrataEngine открывает его на server.py:1199)"
} else {
    Say '  журнал движка не создан - так и задумано: при lazy_load движок стартует с первым запросом (server.py:1196-1197)'
}
Say "  stdout/stderr самого сервера: $serverOut и $serverErr"
Show-Tail $serverOut 6 'хвост stdout сервера'

# --------------------------------------------------------------------------- саботаж
Step 'Контроль саботажа (переименование index.html во ВРЕМЕННОЙ КОПИИ дерева)'
Say "  исходное дерево стенда не трогается: переименовывается $treeIndex"
Say "  страница читается с диска на каждый запрос (server.py:8245), так что кеш браузера тут ни при чём"
$offName = "$treeIndex.kit371-off"
Rename-Item -LiteralPath $treeIndex -NewName 'index.html.kit371-off'
Say "  файл переименован в $offName"
try {
    $badResp = Get-Http "http://127.0.0.1:$Port/"
    $badProblem = Test-HtmlPage $badResp
    if ($badProblem) {
        Say "  GET / после саботажа: HTML пропал ($badProblem) - контроль пойман"
    } else {
        Found 'саботаж не пойман: после исчезновения index.html сервер всё равно отдал HTML (значит страница берётся не из дерева, которое зонд копировал, или котируется из другого места)'
    }
    Show-Tail $serverErr 6 'stderr сервера после саботажа (там трейс FileNotFoundError)'
    # Обратимость: вернуть имя и увидеть HTML снова.
    Rename-Item -LiteralPath $offName -NewName 'index.html'
    $fixedResp = Get-Http "http://127.0.0.1:$Port/"
    $fixedProblem = Test-HtmlPage $fixedResp
    if ($fixedProblem) {
        Found "саботаж необратим: после возвращения index.html страница не вернулась ($fixedProblem)"
    } else {
        Say '  после возвращения файла GET / снова отдаёт HTML - саботаж обратим'
    }
} finally {
    if (Test-Path -LiteralPath $offName) { Rename-Item -LiteralPath $offName -NewName 'index.html' }
}

$origHashAfter = Get-FileHash2 $origIndex
Say "  хеш index.html в стенде до прогона: $origHashBefore"
Say "  хеш index.html в стенде после прогона: $origHashAfter"
if ($origHashBefore -ne $origHashAfter) { Found "зонд изменил исходное дерево стенда ($origIndex) - это дефект самого зонда" }

# --------------------------------------------------------------------------- итог
Step 'Итог'
Say ("  находок: {0}" -f $findings.Count)
if ($findings.Count -gt 0) {
    foreach ($f in $findings) { Say "    - $f" }
    Invoke-Cleanup
    exit 1
}
Say '  всё зелёное: морда Страты поднимается, страница отдаётся, саботаж пойман и обратим.'
Invoke-Cleanup
exit 0
