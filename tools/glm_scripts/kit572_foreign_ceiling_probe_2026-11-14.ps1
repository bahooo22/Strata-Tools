#Requires -Version 7.0
<#
.SYNOPSIS
    Зонд потолка и ног на ЧУЖОМ железе: снимает бандл статистики, лежащий рядом с
    распакованным portable-комплектом, и ничего в комплекте не меняет.

.DESCRIPTION
    Зачем отдельный файл снаружи архива: pack_kit.ps1 перечисляет и хеширует раскладку
    комплекта (Get-Manifest), поэтому новый файл внутри kit\ меняет релизный ассет. Зонд
    трогает только -OutDir, run\ и %APPDATA%\Strata - то есть ровно то, что создаёт сам
    комплект.

    Что зонд мерит и чем (первичники взяты из дерева, а не из памяти):
      * pp/tg Страты - нативный режим движка: bin\strata-q36.exe с --bench-pp/--bench-tg
        делает ТРИ внутренних повтора сам (src/qwen35/q36_engine.cu:4584-4615) и печатает
        "bench <rep>: pp<N> <tok/s>, tg<M> <tok/s>". Сервер, токенизатор и HTTP для меры не
        нужны - на чужой машине это снимает половину отказов.
      * почему ступень не удалась - движок говорит словами ДО отказа: "not enough VRAM for"
        (:1795), строка one_session_fit (:1821, гейт #5715), "illegal memory access"; окно и
        свободную память - "context %d cells, prompt chunk %d, %.2f GiB of VRAM free" (:1872).
      * argv для каждой ноги - не сочиняется, а берётся у комплекта: kit\recommend.py
        --config hardware.json --gguf ... --window W --json. Форму разбирает Get-LegArgv
        ровно как recommend.py:engine_argv: у нового комплекта Страта - это launch.config.args
        (launch.args держат строку веб-морды serve\server.py), у прежнего комплекта и у llama
        - launch.args без первого элемента (путь самого exe). Зонд меняет
        в нём только ручки ноги (build_args, recommend.py:311 в собранном комплекте).
      * pp/tg llama-ноги - HTTP: /completion с timings_per_token, поля timings.prompt_ms и
        predicted_ms (в bin\llama-server-impl.dll эти строки есть; сам .exe - загрузчик).
      * ноги att / reserve / super-chunk / mtp - штатный тюнер комплекта их НЕ умеет:
        --att-mb и STRATA_Q36_SUPER_CHUNK не существуют как ручки в strata_control\
        (живут в q36_engine.cu:4417 и recommend.py:323,329), а для класса E arms нет вовсе
        (tune_knobs.py:238-252). Отсюда и собственный зонд.

    Объём по указанию пользователя: СЕТКИ ПО ВСЕМ ОКНАМ НЕТ. Сначала подъём по лесенке
    до отказа (ceiling.jsonl), затем ноги - только на найденном потолке и ступенью ниже.

    Выходные файлы бандла (отсутствующий файл = «не измерялось», а не ноль):
      hardware.json model.json recommend.json ceiling.jsonl top.jsonl variants.jsonl
      variants-summary.json variants-verdict.json verdict.txt llama-top.json smoke.json
      logs\*.log index.json MANIFEST.json

.EXAMPLE
    # Чужая машина, ОДНА команда: распакованный комплект и путь к GGUF. Снимает потолок,
    # ноги на нём, llama-ногу, морду и упаковывает бандл в zip рядом с -OutDir.
    pwsh -NoProfile -ExecutionPolicy Bypass -File .\kit572_foreign_ceiling_probe_2026-11-14.ps1 `
        -KitDir C:\gpu-infer-kit `
        -Gguf D:\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf `
        -Engine both -All -OutDir .\kit-probe

.EXAMPLE
    # Только проверить, что зонд на этом железе вообще что-то собрался мерить (движок не
    # запускается, GGUF не грузится):
    pwsh -NoProfile -File .\kit572_foreign_ceiling_probe_2026-11-14.ps1 -SelfTest

.EXAMPLE
    # Экономия времени на заведомо большой карте: подъём не по всей лесенке, а по трём
    # верхним ступеням. Запятая - ОДНИМ токеном, без пробелов (иначе pwsh -File раздаёт
    # числа по позиционным параметрам).
    pwsh -NoProfile -File .\kit572_foreign_ceiling_probe_2026-11-14.ps1 `
        -KitDir D:\kit -Gguf D:\models\model.gguf -Windows 131072,163840,229376 -All -OutDir .\kit-probe

КОДЫ ВОЗВРАТА
    0 - снято и находок нет;
    1 - находка: ступень отвергнута, разброс повторов выше порога, нога хуже базиса;
    2 - проверка НЕ состоялась: нет комплекта/exe, GGUF не читается, recommend.py отказал,
        порт занят, JSON не разбирается. Причина печатается именованной.
#>
[CmdletBinding()]
param(
    # --- раскладка чужой машины -------------------------------------------------------
    [string]$KitDir = "",
    [string]$Gguf = "",
    [string]$OutDir = "",
    # --- режимы (по одному большому скрипту на пункт) ---------------------------------
    [switch]$SelfTest,
    [switch]$Plan,
    [switch]$Ceiling,
    [switch]$Variants,
    [switch]$Llama,
    [switch]$Smoke,
    [switch]$Bundle,
    [switch]$All,                                       # ceiling+variants+(llama)+smoke+bundle
    # --- что мерить ------------------------------------------------------------------
    [string]$Engine = "strata",                       # strata | llama | both
    [string]$KvType = "q4_0",
    [string[]]$Windows = @('131072', '163840', '196608', '229376'),
                                                       # лесенка подъёма по указанию пользователя
                                                       # 15.11: 128к-160к-192к-229к. Ступени 196608
                                                       # в правилах комплекта нет - её закрывает
                                                       # Split-OffLadder (база 163840, помеченная
                                                       # basis=extrapolated:163840). Пустой вход
                                                       # (-Windows '') = вся лесенка правил движка.
    [int]$BenchPp = 2048,
    [int]$BenchTg = 64,
    [int]$Passes = 2,                                  # прогонов ноги (парный контроль)
    [int]$StartTimeoutSec = 900,
    [int]$StrataPort = 8082,
    [int]$LlamaPort = 8081,
    [switch]$CeilingOnly,
    [string]$Hardware = "",                            # подмена detect.py для -Plan
    [int]$SabotageAtt = 0,                             # приёмка 3.4: перекрыть att-mb мусором
    [switch]$AllowStandPaths                           # местный прогон: отпечатки своего стенда
                                                       # записывать находкой в MANIFEST, а не блокировать
)

$ErrorActionPreference = 'Stop'
# -Windows доезжает и списком, и одной строкой: через `pwsh -File` запятая массивом не
# передаётся (аргументы — строки), и тогда «лишний» токен binder тихо подсовывал следующему
# по позиции параметру - прогон падал с «для -Engine получено 163840». Нормализация принимает
# оба вида и приводит к числам.
$Windows = @($Windows | ForEach-Object { "$_".Split(',') } | Where-Object { $_.Trim() } |
             ForEach-Object { [int]$_.Trim() } | Sort-Object -Unique)
# Вердикты печатаются по-русски. Консоль по умолчанию кодится OEM-страницей машины: на
# английской Windows (cp437) кириллица превращается в '?' - приславший статистику читает
# «?????» вместо именованной причины отказа. Бросок исключения законен: при перенаправлении
# вывода в файл SetConsoleOutputCP не имеет консоли и .NET кидает IOException.
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
# То же по направлению ОТ child-процесса: Invoke-Capture читает stdout-канал как UTF8 (:217),
# но CPython выбирает кодировку stdout сам: без этих переменных на русскоязычной Windows он
# пишет cp1251 (замерено 15.11 на долитом python из добора: locale=cp1251, stdout=cp1251, а с
# PYTHONUTF8=1 - utf-8). Декодирование cp1251-байт как UTF-8 не кидает ошибки - оно молча
# выдаёт U+FFFD, поэтому русские строки внутри recommend.json (basis, classification.label,
# warnings) уехали бы в бандл испорченными при зелёном коде возврата. Тот же носитель, что у
# комплекта: kit\start.ps1:505-506 ставит ровно эти две переменные.
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
# Путь к самому зонду: именем файла версия не различается (правки едут под тем же именем),
# поэтому MANIFEST подписывает байты и хэш этого файла - см. Get-ProbeIdentity.
$script:ProbeSelfPath = $PSCommandPath
$script:FailReasons = New-Object System.Collections.Generic.List[string]
$script:Warns = New-Object System.Collections.Generic.List[string]
# Код каждого режима по факту прогона: -Bundle пишет его в MANIFEST, чтобы читатель бандла
# видел «эта мера не состоялась» отдельно от «эта мера дала находку».
$script:ModeRc = [ordered]@{}
# Кэш предсказания комплекта: окно -> payload от recommend.py (один вызов дорогое).
$script:RecCache = @{}
$script:RecHits = 0
# Кэш лесенки ступеней по движку: её даёт recommend.rules_for, а не поле "ladder" в JSON.
$script:LadderCache = @{}
# Хэш GGUF считается один раз за прогон: модель весит десятки ГиБ, второй прогон молчал бы
# ещё минуту и ничего не добавил бы к мере.
$script:GgufId = $null
# Класс машины по классификатору комплекта: известен только из auto-ответа recommend.py.
$script:KitClass = ''
# Движок, для которого зонд спрашивает предсказание: без --engine recommend.py идёт циклом
# auto и падает на llama-ветке даже там, где Страта окно поддерживает (проверено живым
# вызовом: --window 229376 без --engine даёт rc=2, со --engine strata - рабочий argv).
$script:RecEngine = 'strata'
# Окно, объявленное самой моделью (gguf_meta: context_length). Известно только после съёмки
# model.json; до неё - ноль, и подсказка про ступень выше лесенки просто молчит.
$script:ModelCtx = 0
# Отпечатки НАШЕГО стенда: их в бандле чужой машины быть не может. Буква диска сама по
# себе не дефект - у того, кто присылает статистику, она своя, и detect.py её пишет честно.
# ОДИНАРНЫЙ обратный слэш, в одинарных кавычках экранирование не обрабатывается: запись
# 'C:\\tmp' меряет литерал с двумя слэшами и никогда не находит реальный путь (проверено).
$STAND_FINGERPRINTS = 'Strata-3060Ti', '_work_with_llm', 'eXample', 'harness\config',
                      'harness/scripts', 'glm\scripts'
# Временные пути, которые НЕ принадлежат нашему стенду: у человека модель legitimately лежит
# в D:\models, а слив - в C:\tmp. Блокировать бандл на таком входе значило бы вынудить
# его править зонд, чтобы вообще отдать статистику, - поэтому только предупреждение.
$SOFT_TMP_MARKS = 'C:\tmp', 'F:\tmp', 'D:\models'

function Say([string]$m) { Write-Host $m }
function Fail([string]$m) {
    # rc=2 обязан называть причину: «молчаливый отказ» неотличим от «не измерялось».
    Say "[FAIL] $m"
    $script:FailReasons.Add($m)
}
function Note([string]$m) { Say "[warn] $m"; $script:Warns.Add($m) }

$script:Ok = 0
$script:Bad = 0
function Chk([string]$name, $got, $want) {
    # Счётчики - на области скрипта: вложенная функция не дотянулась бы до локалей режима.
    if ($got -is [scriptblock]) { $got = (& $got) }
    if ($want -is [scriptblock]) { $want = (& $want) }
    $g = if ($null -eq $got) { '<null>' } else { "$got" }
    $w = if ($null -eq $want) { '<null>' } else { "$want" }
    if ($g -eq $w) { Say "  ok   $name"; $script:Ok++ }
    else { Say "FAIL   ${name}: получено «$g», ожидалось «$w»"; $script:Bad++ }
}

function Ensure-Dir([string]$p) {
    if (-not (Test-Path -LiteralPath $p)) { New-Item -ItemType Directory -Path $p -Force | Out-Null }
}

function Write-Line([string]$path, $obj) {
    # JSONL: одна строка = одна нога. ConvertTo-Json для одного объекта не оборачивает
    # массив, поэтому -AsArray для списков полей обязана быть явной.
    $line = $obj | ConvertTo-Json -Compress -Depth 8
    Add-Content -LiteralPath $path -Value $line -Encoding UTF8
}

function Save-Log([string]$name, [string]$text) {
    $dir = Join-Path $OutDir 'logs'
    Ensure-Dir $dir
    $p = Join-Path $dir ($name + '.log')
    Set-Content -LiteralPath $p -Value $text -Encoding UTF8
    return $p
}

# --------------------------------------------------------------------------- аргументы

function Join-Argv([string[]]$argv) {
    # Windows ProcessStartInfo.Arguments - одна строка: элемент с пробелом в кавычки.
    ($argv | ForEach-Object {
        $s = [string]$_
        if ($s -match '[\s"]') { '"' + ($s -replace '"', '\"') + '"' } else { $s }
    }) -join ' '
}

function Set-FlagArg([string[]]$argv, [string]$flag, [string]$value) {
    # Замена по ИМЕНИ флага, не по позиции: сдвинутый флаг уезжает в чужое место (тот же
    # дефект, что args[7:7) в recommend.py). Если флага нет - дописываем в конец.
    $list = [System.Collections.Generic.List[string]]::new()
    foreach ($a in $argv) { $list.Add([string]$a) }
    $i = $list.IndexOf($flag)
    if ($i -ge 0) {
        if ($i + 1 -lt $list.Count) { $list[$i + 1] = $value } else { $list.Add($value) }
    } else {
        $list.Add($flag); $list.Add($value)
    }
    return ,@($list.ToArray())
}

# --------------------------------------------------------------------------- запуск

function Invoke-Capture {
    <# Запуск с раздельными stdout/stderr и таймаутом. Возвращает объект
       rc / out / err / wall_s / timed_out. Таймаут = «по времени», отдельная причина. #>
    param([string]$Exe, [string[]]$Argv, [string]$WorkDir,
          [hashtable]$Env = @{}, [int]$TimeoutSec = 900)
    if (-not (Test-Path -LiteralPath $Exe)) { throw "нет файла движка: $Exe" }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = (Resolve-Path -LiteralPath $Exe).ProviderPath
    $psi.Arguments = (Join-Argv $Argv)
    $psi.WorkingDirectory = if ($WorkDir) { (Resolve-Path -LiteralPath $WorkDir).ProviderPath } else { (Get-Location).Path }
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    foreach ($k in $Env.Keys) { $psi.EnvironmentVariables[$k] = [string]$Env[$k] }
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    [void]$p.Start()
    $tOut = $p.StandardOutput.ReadToEndAsync()
    $tErr = $p.StandardError.ReadToEndAsync()
    $timedOut = -not $p.WaitForExit([int]($TimeoutSec * 1000))
    if ($timedOut) {
        try { $p.Kill($true) } catch { try { $p.Kill() } catch { } }
        $wall = $sw.Elapsed.TotalSeconds
        Start-Sleep -Milliseconds 200
        $out = ''; $err = ''
        try { $out = $tOut.Result } catch { }
        try { $err = $tErr.Result } catch { }
        return [pscustomobject]@{ rc = -1; out = $out; err = $err; wall_s = [math]::Round($wall, 1); timed_out = $true }
    }
    $wall = $sw.Elapsed.TotalSeconds
    [void]$tOut.Wait([TimeSpan]::FromSeconds(30))
    [void]$tErr.Wait([TimeSpan]::FromSeconds(30))
    return [pscustomobject]@{ rc = $p.ExitCode; out = $tOut.Result; err = $tErr.Result
                              wall_s = [math]::Round($wall, 1); timed_out = $false }
}

# --------------------------------------------------------------------------- носители

function Resolve-Kit {
    # Всё, без чего измерение не состоит, названо именованной причиной и rc=2.
    param([bool]$NeedGguf = $true)
    if (-not $KitDir) { Fail 'нет -KitDir: комплект не указан'; return $null }
    if (-not (Test-Path -LiteralPath $KitDir)) { Fail "-KitDir не существует: $KitDir"; return $null }
    $kit = (Resolve-Path -LiteralPath $KitDir).ProviderPath
    $paths = [pscustomobject]@{
        root        = $kit
        bin         = Join-Path $kit 'bin'
        modules     = Join-Path $kit 'kit'
        run         = Join-Path $kit 'run'
        exeStrata   = Join-Path $kit 'bin\strata-q36.exe'
        exeLlama    = Join-Path $kit 'bin\llama-server.exe'
        py          = Join-Path $kit 'kit\runtime\python\python.exe'
        detect      = Join-Path $kit 'kit\detect.py'
        recommend   = Join-Path $kit 'kit\recommend.py'
        ggufMeta    = Join-Path $kit 'kit\gguf_meta.py'
        cli         = Join-Path $kit 'kit\strata_cli\cli.py'
        startPs1    = Join-Path $kit 'kit\start.ps1'
        serverPy    = Join-Path $kit 'kit\serve\server.py'
    }
    foreach ($need in @('exeStrata', 'detect', 'recommend')) {
        if (-not (Test-Path -LiteralPath $paths.$need)) {
            Fail "в комплекте нет $($need): $($paths.$need) - зонду нечего мерить"; return $null
        }
    }
    if (-not (Test-Path -LiteralPath $paths.py)) {
        # kit\recommend.py пишет ту же развилку (py_exe, recommend.py:148-154): без
        # докачанного runtime берём системный python и честно об этом говорим.
        $sys = (Get-Command python -ErrorAction SilentlyContinue)
        if (-not $sys) { Fail 'нет ни kit\runtime\python\python.exe, ни системного python'; return $null }
        $paths.py = $sys.Source
        Note "python взят из системы ($($paths.py)): докачанного runtime в комплекте нет"
    }
    if ($NeedGguf) {
        if (-not $Gguf) { Fail 'нет -Gguf: геометрия модели неоткуда'; return $null }
        if (-not (Test-Path -LiteralPath $Gguf)) { Fail "-Gguf не существует: $Gguf"; return $null }
        $fi = Get-Item -LiteralPath $Gguf
        if ($fi.Length -lt 1048576) { Fail "-Gguf слишком мал, чтобы быть моделью: $($fi.Length) байт"; return $null }
    }
    if (-not $OutDir) { $script:OutDir = Join-Path (Get-Location).Path "kit-probe-$((Get-Date).ToString('yyyy-MM-dd'))" }
    Ensure-Dir $OutDir
    Ensure-Dir (Join-Path $OutDir 'logs')
    return $paths
}

function Get-FileSha256([string]$path) {
    <# Живой прогон на чужой машине (15.11, RTX 5080) уронил -Bundle на Get-FileHash:
       «The process cannot access the file …smoke-server.err.log because it is being used
       by another process», и при $ErrorActionPreference='Stop' вместе с хэшем погиб и весь
       бандл. Get-FileHash открывает файл с FileShare.Read, а handle перенаправления
       наследуется детьми (start.ps1 -> python serve\server.py -> strata-q36.exe), поэтому
       на занятом на запись логе он падает. Здесь открытие с ReadWrite+Delete и две
       коротких повтора; если файл по-прежнему занят - $null, а не исключение: -Bundle
       подписывает его как «не снят» и бандл уезжает. #>
    for ($try = 1; $try -le 3; $try++) {
        $fs = $null
        try {
            $fs = [System.IO.File]::Open($path, [System.IO.FileMode]::Open,
                                         [System.IO.FileAccess]::Read,
                                         ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
            $sha = [System.Security.Cryptography.SHA256]::Create()
            return ([System.BitConverter]::ToString($sha.ComputeHash($fs)) -replace '-', '').ToLower()
        } catch {
            if ($try -lt 3) { Start-Sleep -Milliseconds 700 } else { return $null }
        } finally {
            if ($fs) { $fs.Dispose() }
        }
    }
    return $null
}

function New-TolerantZip {
    <# Архив бандла, который не гибнет на занятом логе. Compress-Archive открывает каждый
       файл на FileShare.Read - ровно то ограничение, из-за которого на удалённом прогоне
       15.11 сначала споткнулся Get-FileHash: живой движок держит файл открытым на запись,
       а такой режим чтения с чужой записью конфликтует. Здесь каждый носитель открывается
       с FileShare.ReadWrite|Delete, поэтому пишущий процесс упаковке не мешает; что
       всё-таки не читается - в архив не ложится и называется списком, а не обрывает
       упаковку всего замера. Возвращает относительные имена, которые не легли. #>
    param([string]$dir, [string]$zipPath, [string[]]$skip = @())
    Add-Type -AssemblyName System.IO.Compression | Out-Null
    $drop = @()
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    $fs = [System.IO.File]::Open($zipPath, [System.IO.FileMode]::Create,
                                 [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try {
        $archive = New-Object System.IO.Compression.ZipArchive(
            $fs, [System.IO.Compression.ZipArchiveMode]::Create, $true)
        try {
            foreach ($f in @(Get-ChildItem -LiteralPath $dir -Recurse -File)) {
                $rel = $f.FullName.Substring($dir.Length + 1) -replace '\\', '/'
                if ($skip -contains $rel) { continue }
                $in = $null
                try {
                    $in = [System.IO.File]::Open($f.FullName, [System.IO.FileMode]::Open,
                                                 [System.IO.FileAccess]::Read,
                                                 ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
                    $entry = $archive.CreateEntry($rel, [System.IO.Compression.CompressionLevel]::Optimal)
                    $out = $entry.Open()
                    try { $in.CopyTo($out) } finally { $out.Dispose() }
                } catch {
                    $drop += $rel
                } finally { if ($in) { $in.Dispose() } }
            }
        } finally { $archive.Dispose() }
    } finally { $fs.Dispose() }
    return $drop
}

function Get-ZipNames([string]$zipPath) {
    <# Имена записей готового архива: код возврата упаковки ничего не доказывает, а вот
       список лёгших носителей показывает, что занятое состояние стоило одного файла, а не
       всего бандла. Открытие на чтение - с ReadWrite и Delete, как у съёмки хэша: архив
       мог ещё не быть окончательно закрыт пишущим его процессом. #>
    Add-Type -AssemblyName System.IO.Compression | Out-Null
    $fs = [System.IO.File]::Open($zipPath, [System.IO.FileMode]::Open,
                                 [System.IO.FileAccess]::Read,
                                 ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
    try {
        $archive = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Read)
        try { return @($archive.Entries | ForEach-Object { $_.FullName }) } finally { $archive.Dispose() }
    } finally { $fs.Dispose() }
}

function Stop-ProcessTree([int]$targetPid) {
    <# У -Smoke раньше был $p.Kill($true) - это снимал только обёртку pwsh, а python-сервер
       и движок оставались жить: держали порт, VRAM и handle на smoke-server.err.log
       (отсюда занятый файл у -Bundle). taskkill /T снимает дерево детей целиком. #>
    if ($targetPid -le 0) { return $false }
    [void](& taskkill /T /F /PID $targetPid 2>&1)
    return ($LASTEXITCODE -eq 0)
}

function Get-GgufId([string]$path) {
    # Буква диска и путь чужой машины в бандл не ездят: имя + первые 16 hex SHA-256.
    $fi = Get-Item -LiteralPath $path
    $h = Get-FileSha256 $path
    return [pscustomobject]@{ name = $fi.Name; bytes = $fi.Length
                              sha256_16 = $(if ($h) { $h.Substring(0, 16) } else { $null }) }
}

function Get-GgufIdentity([string]$path) {
    if (-not $script:GgufId) { $script:GgufId = Get-GgufId $path }
    return $script:GgufId
}

function Invoke-Kit {
    # Штатный вызов питоновского носителя комплекта. rc=2 = «не состоялось», rc=1 у
    # recommend.py означает «есть предупреждения», а не отказ - поэтому выводим JSON, а не rc.
    param($paths, [string]$scriptPath, [string[]]$argv, [int]$timeout = 300)
    $r = Invoke-Capture -Exe $paths.py -Argv (@($scriptPath) + $argv) -WorkDir $paths.root -TimeoutSec $timeout
    return $r
}

function Get-Recommend {
    <# argv ноги берётся у комплекта: recommend.py --engine E --window W --json.
       Возвращает [pscustomobject] с .launch (.args и .env - у обоих движков, ключа
       .config нет), .rule, .window, .basis, .classification; null + именованная причина
       при rc=2.
       --engine обязателен: без него recommend.py идёт циклом auto и на ступени, которой нет
       в LLAMA_RULES, бросает «окна N нет в лесенке» (recommend.py:483-486), даже когда Страта
       это окно поддерживает - проверено живым вызовом на подмене 16 ГиБ.
       Кэш обязателен: один вызов recommend.py на стенде стоит десятки секунд, а лесенка
       зовёт его на каждую ступень (проверено: 45 с на вызов, 6 ступеней = 4,5 мин).
       Окно ВНЕ лесенки правил - не потерянный прогон: комплект на такое --window отвечает
       rc=2 («окна 262144 нет в лесенке [65536, ...]», тот же путь валидации, что и для
       маленьких окон), а нога измеряет его сама, потому что и Страта, и llama получают окно
       из рук зонда (: --max-context, : --ctx-size). Такие ступени на чужой машине - рабочий
       случай: лесенка прогона 128к-160к-192к-229к содержит 196608, которого нет в
       STRATA_RULES, а 229376 лежит выше верхней ступени LLAMA_RULES. Поэтому предсказание
       снимается на ближайшей нижней ступени, окно ноги остаётся запрошенным, а basis
       помечается extrapolated - читатель бандла видит расчёт, а не притворный замер.
       Ниже нижней ступени экстраполяции нет: пользователь 15.11 снял маленькие окна из
       задачи («не нужны окна менее 80к»), а чинить то, что не мерится, незачем. #>
    param($paths, [string]$config, [int]$window, [string]$gguf)
    $asked = $window
    $key = "$asked|$gguf|$config|$KvType|$script:RecEngine"
    if ($script:RecCache.ContainsKey($key)) { $script:RecHits++; return $script:RecCache[$key] }
    $base = 0
    $ladder = Get-EngineLadder $paths $script:RecEngine
    if (-not $ladder) { return $null }
    $base = Split-OffLadder $asked $ladder
    $probeWindow = if ($base -gt 0) { $base } else { $asked }
    $argv = @('--gguf', $gguf, '--config', $config, '--json', '--kv-type', $KvType,
              '--engine', $script:RecEngine)
    if ($probeWindow -gt 0) { $argv += @('--window', [string]$probeWindow) }
    $r = Invoke-Kit -paths $paths -scriptPath $paths.recommend -argv $argv -timeout 300
    if ($r.rc -eq 2 -or -not $r.out.Trim()) {
        Fail "recommend.py window=$asked rc=$($r.rc): $(($r.err -split "`n" | Where-Object { $_ } | Select-Object -First 2) -join ' | ')"
        return $null
    }
    $obj = $null
    try { $obj = $r.out | ConvertFrom-Json } catch { Fail "recommend.py вывел не JSON (window=$asked): $($_.Exception.Message)"; return $null }
    if (-not $obj.PSObject.Properties['launch']) { Fail "recommend.py: в выводе нет launch (window=$asked)"; return $null }
    if ($base -gt 0) {
        [void](Add-ExtrapolatedBasis $obj $asked $base)
        Note "окно $asked вне лесенки $script:RecEngine - правило взято со ступени $base, окно ноги остаётся $asked, basis=extrapolated:$base"
    }
    $script:RecCache[$key] = $obj
    return $obj
}

function Get-EngineLadder {
    <# Лесенку ступеней зонд берёт у того же носителя, которым её валидирует комплект:
       recommend.rules_for(engine) = STRATA_RULES / LLAMA_RULES. Поле "ladder" в JSON
       непригодно: оно печатает полную константу LADDER (recommend.py:594), а валидация
       --window сверяет с rules_for (:484-486) - на 16 ГиБ llama-нога получила бы ступень
       229376, которую комплект отвергает. Импорт modules дешёвый (секунды), в отличие от
       самого recommend.py. #>
    param($paths, [string]$engine)
    if ($script:LadderCache.ContainsKey($engine)) { return $script:LadderCache[$engine] }
    $code = "import sys,json; sys.path.insert(0, r'$($paths.modules)'); " +
            "import recommend; print(json.dumps([int(r['window']) for r in recommend.rules_for('$engine')]))"
    $r = Invoke-Capture -Exe $paths.py -Argv @('-c', $code) -WorkDir $paths.root -TimeoutSec 180
    if ($r.rc -ne 0) { Fail "лесенка $engine не снята (rc=$($r.rc)): $((($r.err -split "`n" | Where-Object { $_ } | Select-Object -First 1) -join ''))"; return $null }
    $wins = $null
    try { $wins = @(($r.out -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 1) | ForEach-Object { $_.Trim() } | ConvertFrom-Json) }
    catch { Fail "лесенка $engine не разобрана из вывода: $($_.Exception.Message)"; return $null }
    if (-not $wins.Count) { Fail "лесенка $engine пуста: правил в комплекте нет"; return $null }
    $script:LadderCache[$engine] = $wins
    return $wins
}

function Split-OffLadder {
    <# Окно ВНЕ лесенки правил: база - ближайшая ступень не выше запрошенного окна, её правило
       и serves (окно ноги при этом остаётся запрошенным). Возвращает 0, если окно совпало со
       ступенью (предсказание снимается прямо на нём), либо лежит ниже нижней ступени, либо
       это авто-вызов без --window: 0 и меньше - не «окно», а вызов `-Smoke` и
       Write-CoreFiles, подмена ступени превратила бы auto-путь в ногу с --max-context 0.
       Ниже нижней ступени экстраполяции нет: пользователь 15.11 снял маленькие окна из задачи.
       Промахи между ступенями - рабочий случай, а не экзотика: лесенка 128к-160к-192к-229к
       содержит 196608, которого в STRATA_RULES нет, а 229376 лежит выше верхней ступени
       LLAMA_RULES (163840), где llama-нога тоже обязана сняться. #>
    param([int]$Window, $EngineLadder)
    $known = @(foreach ($x in $EngineLadder) { [int]$x }) | Sort-Object
    if ($Window -le 0 -or -not $known.Count -or $known -contains $Window) { return 0 }
    $base = 0
    foreach ($x in $known) { if ($x -lt $Window) { $base = $x } }
    return [int]$base
}

function Add-ExtrapolatedBasis {
    <# Переподпись предсказания под окно выше верхней ступени: окно ноги остаётся
       запрошенным, правило остаётся правилом верхней ступени, а basis получает имя
       ступени-базы. Метка нарочно НЕ formula и НЕ measured: читатель бандла обязан отличать
       «у комплекта есть правило для этого окна» от «правило взято с другой ступени». #>
    param($Rec, [int]$Window, [int]$BaseWindow)
    if (-not $Rec) { return $null }
    $Rec.window = $Window
    $Rec.basis = "extrapolated:$BaseWindow"
    return $Rec
}

function Get-RunLadder {
    <# Лесенка прогона: ступени -Windows берутся дословно (по умолчанию 128к-160к-192к-229к -
       указание пользователя 15.11, маленькие окна из задачи сняты), пустой вход
       (-Windows '') - вся лесенка правил движка.
       Ступень, которой нет в правилах этого движка (196608 у Страты; 196608 и 229376 у
       llama, чья лесенка кончается 163840), мерить можно: окно ноге назначает зонд, а
       правило берётся с ближайшей нижней ступени и помечается basis=extrapolated. Раньше
       такие ступени отсекались, и llama-нога теряла половину интересующей машину области.
       Окно НИЖЕ нижней ступени правил не экстраполируется ни у одного движка: recommend.py
       отвергает его rc=2, поэтому причина называется здесь, а не после питоновского вызова.
       Объявленное моделью окно (gguf_meta на чужой модели: context_length=262144) в
       лесенку не подмешивается - оно печатается подсказкой, чтобы пятую ступень добавил
       сам оператор: каждая ступень стоит загрузки весов. #>
    param($paths, [string]$engine)
    $rungs = @(foreach ($x in (Get-EngineLadder $paths $engine)) { [int]$x })
    if (-not $rungs) { return $null }
    $want = @(foreach ($x in $Windows) { [int]$x })
    if (-not $want.Count) { return $rungs }
    $min = ($rungs | Measure-Object -Minimum).Minimum
    $low = @(foreach ($x in $want) { if ($x -lt $min) { $x } })
    if ($low.Count) {
        Fail "ступени $($low -join ', ') - ниже первой ступени правил $engine ($min): зонд их не измеряет, маленький контекст из задачи снят"
        return $null
    }
    $off = @(foreach ($x in $want) { if ($rungs -notcontains $x) { $x } })
    if ($off.Count) {
        Note "у $engine нет правил для ступеней $($off -join ', '): окно назначает зонд, правило берётся с ближайшей нижней ступени, basis=extrapolated:<ступень>"
    }
    $top = ($want | Measure-Object -Maximum).Maximum
    if ([int]$script:ModelCtx -gt $top) {
        Note "модель объявляет окно $([int]$script:ModelCtx) выше верхней ступени прогона ($top): чтобы мерить и его, добавить $([int]$script:ModelCtx) в -Windows"
    }
    return @($want | Sort-Object -Unique)
}

function Get-HardwareFile($paths, [string]$name = 'hardware.json') {
    # hardware.json - штатный носитель статистики (detect.py), а не сочинённая секция.
    $dst = Join-Path $OutDir $name
    if ($Hardware) {
        if (-not (Test-Path -LiteralPath $Hardware)) { Fail "-Hardware не читается: $Hardware"; return $null }
        Copy-Item -LiteralPath $Hardware -Destination $dst -Force
        return $dst
    }
    $r = Invoke-Kit -paths $paths -scriptPath $paths.detect -argv @('--out', $dst, '--model', $Gguf) -timeout 180
    if ($r.rc -eq 2) { Fail "detect.py rc=2: $(($r.err -split "`n" | Where-Object { $_ } | Select-Object -First 2) -join ' | ')"; return $null }
    if (-not (Test-Path -LiteralPath $dst)) { Fail "detect.py не записал $dst (rc=$($r.rc))"; return $null }
    return $dst
}

function Write-CoreFiles {
    <# model.json + recommend.json - два файла, без которых бандл не отвечает на два вопроса
       формата: «идентична ли модель нашей» и «что комплект предсказал ДО всяких правок».
       recommend.json пишется ОДНИМ auto-вызовом без --window: поле classification есть
       только в auto-ответе, на asked-пути его нет (проверено на подмене 16 ГиБ - колонка
       class из ступени всегда пустая).
       Из геометрии вырезается file: это путь, а путь чужой машины (буква диска) в бандл не
       едет - то же правило, по которому Get-GgufId отдаёт имя + sha256_16 вместо пути. #>
    param($paths, [string]$hw)
    $id = Get-GgufIdentity $Gguf
    $r = Invoke-Kit -paths $paths -scriptPath $paths.ggufMeta -argv @('--gguf', $Gguf) -timeout 300
    if ($r.rc -ne 0 -or -not $r.out.Trim()) {
        Fail "gguf_meta.py rc=$($r.rc): $(($r.err -split "`n" | Where-Object { $_ } | Select-Object -First 2) -join ' | ')"
        return $null
    }
    $geom = $null
    try { $geom = $r.out | ConvertFrom-Json } catch { Fail "gguf_meta.py вывел не JSON: $($_.Exception.Message)"; return $null }
    $geom.PSObject.Properties.Remove('file')
    # Объявленное моделью окно - носитель следующей ступени подъёма: на чужой 16 ГиБ оно
    # больше верхней ступени правил, и без него зонд не мерит штатный режим машины.
    $script:ModelCtx = 0
    if ($geom.PSObject.Properties['context_length']) { $script:ModelCtx = [int]$geom.context_length }
    $gib = [math]::Round($id.bytes / 1GB, 2)
    [pscustomobject]@{ ident = $id; gib = $gib; geometry = $geom } |
        ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutDir 'model.json') -Encoding UTF8
    $script:RecEngine = 'strata'
    $rec = Get-Recommend $paths $hw 0 $Gguf
    if (-not $rec) { return $null }
    $rec | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutDir 'recommend.json') -Encoding UTF8
    $script:KitClass = [string]$rec.classification.class
    Say ("модель: $($id.name) $gib ГиБ sha=$($id.sha256_16) | предсказание комплекта: basis=$($rec.basis) класс=$($script:KitClass) окно=$($rec.window)")
    return $rec
}

# --------------------------------------------------------------------------- разбор меры

function Split-Reason {
    <# Причина отказа - именованная, по строкам движка: память / время / обвал CUDA /
       прочее. Без этого «ступень не прошла» неотличимо от «упало на ровном месте». #>
    param([int]$rc, [bool]$timedOut, [string]$err, [string]$out)
    $t = ($err + "`n" + $out)
    if ($timedOut) { return 'time' }
    if ($t -match 'illegal memory access') { return 'av' }
    # Ветвки развёрнуты отдельными if: у -and и -or в PowerShell ОДИНАКОВЫЙ приоритет,
    # они читаются слева направо, и «A -or B -or C -and D» = «((A -or B) -or C) -and D» -
    # такое условие молча теряет ветку OOM.
    if ($t -match 'not enough VRAM') { return 'oom' }
    if ($t -match 'cannot fit') { return 'oom' }
    # Отказ гейта #5715 имеет СВОЮ формулировку, и она не содержит ни слова VRAM, ни «cannot
    # fit»: первичник context_fit.hpp:60-66 печатает «a context of N tokens does not fit on
    # this graphics card: ... only X GiB is free after the model. Start it again with a
    # shorter context (M tokens fit here)». Без этой ветки ступень падала как engine-rc-1 -
    # то есть «движок непонятно почему умер» вместо «памяти не хватило, вот какое окно влезет».
    if ($t -match 'does not fit on this graphics card') { return 'ctx-fit' }
    if (($t -match 'VRAM') -and ($t -match '(?i)refus|shorter --max-context')) { return 'oom' }
    if (($rc -eq 2) -and ($t -match 'takes')) { return 'bad-arg' }
    if ($rc -ne 0) { return "engine-rc-$rc" }
    return 'none'
}

function Parse-Bench([string]$stdout) {
    <# Формат строки - первичник q36_engine.cu:4603: "bench %d: pp%d %.1f tok/s, tg%d %.1f tok/s".
       Повторов ровно три (цикл :4586), каждый после E.reset() с одним и тем же сидем 1234,
       поэтому различие между ними - не промпт, а холодность. Нулевой повтор холодный: страницы
       KV и экспертов ещё не в page cache. На нашем стенде на 128k это 419.2 против 489.8/500.6,
       на 96k - разброс 53.9 %: медиана и порог шума по всем трём повторям превращают
       холодный старт в «шум», и тогда ни одна нога не выглядит лучше базиса.
       Поэтому pp/tg и разброс считаются по rep>=1, а тёплых меньше двух - по всем, но
       .reps честно говорит, сколько чисел реально вошло. #>
    $re = [regex]'bench\s+(\d+):\s+pp(\d+)\s+([0-9.]+)\s+tok/s,\s+tg(\d+)\s+([0-9.]+)\s+tok/s'
    $ms = $re.Matches($stdout)
    $all = @(); $warm = @()
    foreach ($m in $ms) {
        $one = [pscustomobject]@{ rep = [int]$m.Groups[1].Value; pp = [double]$m.Groups[3].Value
                                  tgn = [int]$m.Groups[4].Value; tg = [double]$m.Groups[5].Value }
        $all += $one
        if ($one.rep -ge 1) { $warm += $one }
    }
    $use = if ($warm.Count -ge 2) { $warm } else { $all }
    $pp = @($use | ForEach-Object { $_.pp })
    $tg = @($use | Where-Object { $_.tgn -gt 0 } | ForEach-Object { $_.tg })
    return [pscustomobject]@{ reps = $use.Count; reps_total = $all.Count; pp = $pp; tg = $tg }
}

function Stat-Set([double[]]$xs) {
    if (-not $xs -or $xs.Count -eq 0) { return [pscustomobject]@{ median = $null; spread_pct = $null; n = 0 } }
    $s = $xs | Sort-Object
    $n = $s.Count
    $med = if ($n % 2) { $s[[int](($n - 1) / 2)] } else { ($s[$n / 2 - 1] + $s[$n / 2]) / 2.0 }
    $min = ($s | Measure-Object -Minimum).Minimum
    $max = ($s | Measure-Object -Maximum).Maximum
    $spread = if ($min -gt 0) { [math]::Round(100.0 * ($max - $min) / $min, 1) } else { $null }
    return [pscustomobject]@{ median = [math]::Round($med, 1); spread_pct = $spread; n = $n }
}

function Parse-EngineFacts([string]$stderr) {
    # Факты движка: принятое окно (после всех клампов), свободная VRAM, гибрид экспертов,
    # авто-чанк. Это то, чем зонд доказывает, что окно REALLY снято, а не молча срезано.
    # Число «tokens fit here» движок отдаёт сам в отказе гейта #5715 (context_fit.hpp:63-65):
    # это не догадка зонда, а предложение движка - на 160k оно и есть ответ «почему ступень
    # не прошла» и какое окно на ЭТОМ правиле ещё влезает.
    $ctx = $null; $free = $null; $chunk = $null; $hyb = $null; $fit = $null
    if ($stderr -match 'context\s+(\d+)\s+cells') { $ctx = [int]$Matches[1] }
    if ($stderr -match '([0-9.]+)\s+GiB of VRAM free') { $free = [double]$Matches[1] }
    if ($stderr -match 'prompt chunk\s+(\d+)') { $chunk = [int]$Matches[1] }
    if ($stderr -match 'hybrid experts:\s+(\d+)\s+of\s+(\d+)') { $hyb = [int]$Matches[1] }
    if ($stderr -match '(\d+)\s+tokens fit here') { $fit = [int]$Matches[1] }
    return [pscustomobject]@{ accepted_context = $ctx; vram_free_at_load_gib = $free
                              prompt_chunk = $chunk; hybrid_expert_rows = $hyb
                              fit_max_tokens = $fit }
}

# --------------------------------------------------------------------------- Страта

function Get-LegArgv($rec) {
    <# Форму ноги отдаёт комплект, и с 15.11 у неё ДВЕ формы: в прежней (и в нашем стенде)
       launch.args = [путь exe, --native, …] - первый элемент снимается; в новой веб-морде
       recommend.py возвращает строку запуска сервера (serve\server.py --engine strata
       --config run\strata.json --host --port), а аргументы самого движка переехали в
       launch.config.args без бинарника и без --serve (recommend.py:engine_argv читает ровно
       так). Разбор по признаку формы, а не по позиции --native: на чужом прогоне 15.11
       прежний код взял launch.args у новой формы, не нашёл в них --native и отменил весь
       -Ceiling, хотя рабочий argv был в config.args. #>
    if ($rec.launch.config -and $rec.launch.config.args) {
        return [string[]]@($rec.launch.config.args | ForEach-Object { [string]$_ })
    }
    $raw = @($rec.launch.args | ForEach-Object { [string]$_ })
    if ($raw.Count -eq 0) { return $null }
    if ($raw[0] -match '[/\\](strata-q36|llama-server)(\.exe)?$') { $raw = @($raw[1..($raw.Count - 1)]) }
    return [string[]]$raw
}

function Test-LegArgv([string[]]$argv) {
    # Модель Страта принимает позиционным аргументом после --native: если предсказание
    # комплекта дошло до движка без него, движок ответит «--model is required» (rc=2), и
    # лесенка покажет отказ там, где измерение не состоялось. Причина называется до запуска.
    if (-not $argv) { return 'в предсказании комплекта нет launch.args' }
    $i = [Array]::IndexOf($argv, '--native')
    if ($i -lt 0) { return "в argv нет --native с путём GGUF: $(Join-Argv $argv)" }
    if ($i + 1 -ge $argv.Count) { return 'после --native не идёт путь модели' }
    if (-not (Test-Path -LiteralPath $argv[$i + 1])) { return "модель из предсказания не читается: $($argv[$i + 1])" }
    return ''
}

function Invoke-StrataLeg {
    <# Одна нога = один запуск движка в нативном бенч-режиме. Три внутренних повтора
       делает сам движок (q36_engine.cu:4590), поэтому повторы ноги не стоят второй
       загрузки модели - а загрузка на чужой машине и есть дорогое. #>
    param($paths, $rec, [string]$label, [int]$window, [int]$attMb, [int]$reserve,
          [int]$superChunk, [int]$mtp, [int]$pass)
    # Приёмка 3.4: саботаж обязан дойти до JSONL, а не до фильтра в голове. Значение вне
    # 64..512 движок отвергает сам (q36_engine.cu:4492, rc=2) - причина считается по строке.
    if ($SabotageAtt -gt 0) { $attMb = $SabotageAtt }
    $argv = Get-LegArgv $rec
    $env = @{}
    foreach ($k in $rec.launch.env.PSObject.Properties.Name) { $env[$k] = [string]$rec.launch.env.$k }
    if ($attMb -gt 0) { $argv = Set-FlagArg $argv '--att-mb' ([string]$attMb) }
    if ($reserve -gt 0) { $argv = Set-FlagArg $argv '--vram-reserve-mib' ([string]$reserve) }
    if ($mtp -ge 0) { $argv = Set-FlagArg $argv '--mtp' ([string]$mtp) }
    $argv = Set-FlagArg $argv '--kv-type' $KvType
    $argv = Set-FlagArg $argv '--max-context' ([string]$window)
    if ($superChunk -gt 0) { $env['STRATA_Q36_SUPER_CHUNK'] = [string]$superChunk }
    $argv = $argv + @('--bench-pp', [string]$BenchPp, '--bench-tg', [string]$BenchTg)
    $r = Invoke-Capture -Exe $paths.exeStrata -Argv $argv -WorkDir $paths.root -Env $env `
                        -TimeoutSec $StartTimeoutSec
    $facts = Parse-EngineFacts $r.err
    $b = Parse-Bench $r.out
    $st = Stat-Set $b.pp
    $stt = Stat-Set $b.tg
    $logName = "strata-$label-w$window-a$attMb-r$reserve-n$superChunk-mtp$mtp-p$pass"
    $log = Save-Log $logName ("### rc=" + $r.rc + " wall=" + $r.wall_s + "`n`n--- stdout ---`n" + $r.out + "`n--- stderr ---`n" + $r.err)
    return [pscustomobject]@{
        engine = 'strata'; label = $label; pass = $pass; window = $window
        att_mb = $attMb; vram_reserve_mib = $reserve; super_chunk = $superChunk; mtp = $mtp
        kv_type = $KvType; bench_pp_tokens = $BenchPp; bench_tg_tokens = $BenchTg
        rc = $r.rc; reason = (Split-Reason $r.rc $r.timed_out $r.err $r.out)
        basis = ('predicted:' + [string]$rec.basis)
        pp_tok_s = $st.median; pp_spread_pct = $st.spread_pct; pp_reps = $b.reps
        pp_reps_total = $b.reps_total
        tg_tok_s = $stt.median; tg_spread_pct = $stt.spread_pct
        accepted_context = $facts.accepted_context; prompt_chunk = $facts.prompt_chunk
        vram_free_at_load_gib = $facts.vram_free_at_load_gib
        fit_max_tokens = $facts.fit_max_tokens
        hybrid_expert_rows = $facts.hybrid_expert_rows
        wall_s = $r.wall_s; timed_out = $r.timed_out
        log = "logs/$(Split-Path $logName -Leaf).log"
    }
}

function Get-StrataArms($rec, [switch]$VariantsOnly) {
    # Ноги ПЕРЕВЫВОРАЧИВАЮТ одну ручку относительно правила комплекта на ЭТОМ окне.
    # Пары - из плана: att 256/512, reserve 512/1024, super N 4/8, mtp 0/2.
    $r = $rec.rule
    $base = [pscustomobject]@{ att_mb = [int]$r.att_mb; reserve = [int]$r.reserve_mib
                               super = [int]$r.super_chunk; mtp = [int]$r.mtp }
    $arms = @()
    $arms += ,@('att-low', $base.att_mb, $base.reserve, $base.super, $base.mtp)
    $flip = @{
        att_low = @(128, [int]$base.att_mb)
        reserve_high = @([int]$base.reserve, 1024)
        super_pair = @(4, 8)
        mtp_pair = @(0, 2)
    }
    foreach ($p in $flip.att_low) { if ($p -ne $base.att_mb) { $arms += ,@('att', $p, $base.reserve, $base.super, $base.mtp) } }
    if ($base.reserve -lt 1024) { $arms += ,@('reserve', $base.att_mb, 1024, $base.super, $base.mtp) }
    foreach ($p in $flip.super_pair) { if ($p -ne $base.super) { $arms += ,@('super', $base.att_mb, $base.reserve, $p, $base.mtp) } }
    foreach ($p in $flip.mtp_pair) { if ($p -ne $base.mtp) { $arms += ,@('mtp', $base.att_mb, $base.reserve, $base.super, $p) } }
    return ,@($arms)
}

# --------------------------------------------------------------------------- llama

function Invoke-LlamaLeg {
    <# У llama-ноги в комплекте нет нативного бенч-режима: считаем pp/tg по HTTP
       /completion с timings_per_token (поля есть в bin\llama-server-impl.dll). #>
    param($paths, $rec, [string]$label, [int]$window, [hashtable]$overrides, [int]$pass)
    $argv = Get-LegArgv $rec
    if (-not $argv) { Fail 'у llama-предсказания комплекта нет launch.args'; return $null }
    foreach ($k in $overrides.Keys) {
        $argv = switch ($k) {
            'ncmoe' { Set-FlagArg $argv '--n-cpu-moe' ([string]$overrides[$k]) }
            'ub'    { Set-FlagArg $argv '-ub' ([string]$overrides[$k]) }
            'b'     { Set-FlagArg $argv '-b' ([string]$overrides[$k]) }
            'ctx'   { Set-FlagArg $argv '--ctx-size' ([string]$overrides[$k]) }
            'kv'    { $a = Set-FlagArg $argv '-ctk' ([string]$overrides[$k]); Set-FlagArg $a '-ctv' ([string]$overrides[$k]) }
            default { $argv }
        }
    }
    $argv = Set-FlagArg $argv '--ctx-size' ([string]$window)
    $argv = Set-FlagArg $argv '--port' ([string]$LlamaPort)
    $argv = Set-FlagArg $argv '--host' '127.0.0.1'
    $outLog = Join-Path $OutDir "logs\llama-$label-w$window-p$pass.out.log"
    $errLog = Join-Path $OutDir "logs\llama-$label-w$window-p$pass.err.log"
    Ensure-Dir (Join-Path $OutDir 'logs')
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $p = $null
    try {
        $p = Start-Process -FilePath $paths.exeLlama -ArgumentList (Join-Argv $argv) `
                           -WorkingDirectory $paths.root -NoNewWindow -PassThru `
                           -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    } catch { Fail "llama-server не стартовал: $($_.Exception.Message)"; return $null }
    $ready = $false
    $deadline = (Get-Date).AddSeconds($StartTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if ($p.HasExited) { break }
        try {
            [void](Invoke-WebRequest -Uri "http://127.0.0.1:$LlamaPort/health" -TimeoutSec 3 -UseBasicParsing)
            $ready = $true; break
        } catch { Start-Sleep -Milliseconds 1500 }
    }
    $load_s = [math]::Round($sw.Elapsed.TotalSeconds, 1)
    $row = [ordered]@{ engine = 'llama'; label = $label; pass = $pass; window = $window
                       ncmoe = $overrides['ncmoe']; ub = $overrides['ub']; b = $overrides['b']
                       kv_type = [string]$overrides['kv']; load_s = $load_s; ready = $ready
                       port = $LlamaPort; basis = [string]$rec.basis
                       log = "logs/llama-$label-w$window-p$pass.err.log" }
    $pp = @(); $tg = @()
    if ($ready) {
        $prompt = ('x ' * ($BenchPp))   # синтетика: длина важна, содержание нет (temp 0)
        for ($i = 0; $i -lt [Math]::Max(1, $Passes); $i++) {
            $body = @{ prompt = $prompt; n_predict = $BenchTg; temperature = 0
                       timings_per_token = $true } | ConvertTo-Json -Compress
            try {
                $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$LlamaPort/completion" -Method Post `
                                          -ContentType 'application/json' -Body $body -TimeoutSec $StartTimeoutSec
                $t = $resp.timings
                if ($t -and $t.prompt_ms -gt 0) {
                    $pp += [math]::Round(($t.prompt_n / $t.prompt_ms) * 1000.0, 1)
                    $tg += [math]::Round(($t.predicted_n / $t.predicted_ms) * 1000.0, 1)
                }
            } catch { Note "llama /completion:$($_.Exception.Message)" }
        }
    }
    $vram = Get-VramNow       # снимаем ДО Kill: после остановки сервера пик не поймать
    try { if (-not $p.HasExited) { $p.Kill($true) } } catch { }
    Start-Sleep -Milliseconds 500
    $st = Stat-Set $pp; $stt = Stat-Set $tg
    $tail = ''
    if (Test-Path -LiteralPath $errLog) { $tail = (Get-Content -LiteralPath $errLog -Tail 40) -join "`n" }
    $row['rc'] = $(if ($ready -and $st.median) { 0 } elseif ($ready) { 3 } else { 4 })
    $row['reason'] = $(if (-not $ready) { if ($p.HasExited) { 'load-failed' } else { 'time' } }
                        elseif (-not $st.median) { 'no-timings' } else { 'none' })
    $row['pp_tok_s'] = $st.median; $row['pp_spread_pct'] = $st.spread_pct
    $row['tg_tok_s'] = $stt.median; $row['tg_spread_pct'] = $stt.spread_pct
    $row['vram_used_mib_live'] = $vram
    $row['stderr_tail'] = ($tail -split "`n" | Select-Object -Last 6) -join ' | '
    return [pscustomobject]$row
}

function Get-VramNow {
    # VRAM по nvidia-smi СНАРУЖИ процесса: для llama-ноги это единственная мерка, потому
    # что сервер своих пиков не печатает. Нет утилиты - поля нет, и в бандле это видно.
    $nvidia = @(Join-Path $env:SystemRoot 'System32\nvidia-smi.exe',
                'C:\Windows\System32\nvidia-smi.exe') | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $nvidia) { return $null }
    try {
        $line = & $nvidia --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1
        $n = 0
        if ([int]::TryParse(("$line" -replace '[^0-9]', ''), [ref] $n)) { return $n }
    } catch { }
    return $null
}

# --------------------------------------------------------------------------- smoke

function Invoke-Smoke($paths, $hardware) {
    <# Контроль НЕ движка, а морды: веб-сервер жив, /props отдаёт окно, а инлайн-промпт
       проходит через `strata_cli` suites. standard-v1 в архиве недоступен (нет фикстур
       MANIFEST.sha256 -> CorpusError rc=5, strata_cli/bench_standard.py:94,104) - берём
       serving-smoke. Точки входа `strata` в комплекте нет: у strata_cli нет __main__.py,
       поэтому рабочий вызов - через -c. #>
    $srvLog = Join-Path $OutDir 'logs\smoke-server.log'
    Ensure-Dir (Join-Path $OutDir 'logs')
    if (-not (Test-Path -LiteralPath $paths.startPs1)) { Fail "нет kit\start.ps1: $paths.startPs1"; return $null }
    # Webui-набор в релизном архиве НЕ едет: Get-Manifest в pack_kit.ps1 перечисляет
    # detect/classify/recommend/start.ps1 и движки, а kit\serve\ и kit\strata_cli\ в этом
    # списке отсутствуют (проверено на собранном комплекте). Без них мерить морду нечем, и
    # молчать об этом зонд не вправе: отказ обязан называть, чего именно не хватает.
    # Скобки обязательны: без них член-доступ `.PSObject.Properties` связывается раньше
    # приведения типа и перебирает свойства хэш-таблицы (IsReadOnly, Keys, Count), а не
    # имена требуемых файлов - отказ печатал «нет в комплекте IsReadOnly: False».
    $need = [ordered]@{ 'kit\serve\server.py' = $paths.serverPy; 'kit\strata_cli' = (Split-Path $paths.cli -Parent) }
    foreach ($name in $need.Keys) {
        if (-not (Test-Path -LiteralPath $need[$name])) {
            Fail "в комплекте нет ${name}: $($need[$name]) - морду комплекта нечем мерить, smoke-нога требует долитый webui-набор рядом с архивом"
            return $null
        }
    }
    $startArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $paths.startPs1,
                  '-Gguf', $Gguf, '-Engine', 'strata', '-Window', [string]$smokeWindow,
                  '-Yes', '-NoBrowser', '-StartTimeoutSec', [string]$StartTimeoutSec)
    $self = (Get-Process -Id $PID).Path
    if (-not $self) { Fail 'не удалось узнать путь pwsh: морду комплекта нечем поднять'; return $null }
    $p = Start-Process -FilePath $self -ArgumentList ($startArgs | ForEach-Object {
            if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) `
                       -WorkingDirectory $paths.root -PassThru -WindowStyle Hidden `
                       -RedirectStandardOutput $srvLog -RedirectStandardError (Join-Path $OutDir 'logs\smoke-server.err.log')
    $props = $null
    $deadline = (Get-Date).AddSeconds($StartTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try { $props = Invoke-RestMethod -Uri "http://127.0.0.1:$StrataPort/props" -TimeoutSec 5; break }
        catch { Start-Sleep -Milliseconds 2000 }
    }
    $out = Join-Path $OutDir 'smoke-bench.json'
    $bench = $null
    if ($props) {
        $cli = 'import sys; from strata_cli.cli import main; sys.exit(main())'
        $argv = @('-c', $cli, 'bench', 'run', '--url', "http://127.0.0.1:$StrataPort",
                  '--suite', 'serving-smoke', '--out', $out, '--output', 'json')
        $env = @{ PYTHONPATH = $paths.modules }
        $bench = Invoke-Capture -Exe $paths.py -Argv $argv -WorkDir $paths.root -Env $env -TimeoutSec 900
    }
    # Снимать надо ВСЁ дерево, а не только обёртку: у $p.Kill() python-сервер и движок
    # остаются живыми, держат порт, VRAM и handle на smoke-server.err.log - из-за этого
    # -Bundle не мог снять хэш лога (прогон 15.11 на RTX 5080), а следующий прогон упёрся
    # бы в занятый порт.
    $treeKilled = $false
    try { if (-not $p.HasExited) { $treeKilled = Stop-ProcessTree $p.Id } } catch { }
    try { if (-not $p.HasExited) { $p.Kill($true) } } catch { }
    Start-Sleep -Milliseconds 500
    $portOpen = $true
    try {
        # Открыт порт = серв ещё служит. Отказ приходит исключением, а не ложным
        # флагом, поэтому Connected читается только после удачного Wait.
        $c = [System.Net.Sockets.TcpClient]::new()
        $done = $c.ConnectAsync('127.0.0.1', $StrataPort).Wait(1500)
        $portOpen = ($done -and $c.Connected)
        $c.Close()
    } catch { $portOpen = $false }
    $row = [ordered]@{ rc = $(if ($props -and $bench -and $bench.rc -eq 0) { 0 } else { 3 })
                       reason = $(if (-not $props) { 'server-not-ready' } elseif ($bench.rc -ne 0) { "bench-rc-$($bench.rc)" } else { 'none' })
                       port = $StrataPort
                       tree_killed = $treeKilled
                       port_open_after = $portOpen
                       props_n_ctx = $(if ($props) { $props.n_ctx } else { $null })
                       props_max_context = $(if ($props) { $props.max_context } else { $null })
                       props_model = $(if ($props) { [string]$props.model_name } else { $null })
                       bench_out = $(if (Test-Path -LiteralPath $out) { 'smoke-bench.json' } else { $null })
                       bench_stdout = $(if ($bench) { ($bench.out -split "`n" | Select-Object -Last 8) -join ' | ' } else { $null })
                       bench_stderr = $(if ($bench) { ($bench.err -split "`n" | Select-Object -Last 4) -join ' | ' } else { $null })
                       server_log = 'logs/smoke-server.log' }
    Set-Content -LiteralPath (Join-Path $OutDir 'smoke.json') -Value (([pscustomobject]$row) | ConvertTo-Json -Depth 6) -Encoding UTF8
    return [pscustomobject]$row
}

# --------------------------------------------------------------------------- гейты

function Test-NoStandPaths {
    <# Тот же смысл, что у -TextGate комплекта: в бандле не должно быть отпечатков НАШЕГО
       стенда. Мерка по фактическим файлам, а не по намерениям; чужая буква диска - не
       находка, её detect.py пишет честно. Список меток передаётся: жёсткие отпечатки
       блокируют отдачу бандла, мягкие (чужие временные пути) - только печатаются. #>
    param([string]$dir, [string[]]$Marks = $STAND_FINGERPRINTS)
    $hits = @()
    foreach ($f in Get-ChildItem -LiteralPath $dir -Recurse -Include *.json, *.jsonl, *.txt -File) {
        $txt = Get-Content -LiteralPath $f.FullName -Raw -ErrorAction SilentlyContinue
        if (-not $txt) { continue }
        # ConvertTo-Json удваивает обратный слэш, лог пишет его одинарный: сверять оба вида.
        $norm = $txt -replace '\\\\', '\'
        foreach ($p in $Marks) {
            if ($txt.Contains($p) -or $norm.Contains($p)) { $hits += "$($f.Name): $p" }
        }
    }
    # Без ", @"-обёртки: на вызывающей стороне @(f) с return ,@(...) даёт Count = 1 ВСЕГДА
    # (проверено на пустом/одном/двух находок входе), то есть гейт молчал бы как зелёный.
    return $hits
}

function Test-LegFiles {
    <# Зелёный вердикт не имеет права опираться на бандл, где ноги есть файлом, но ни одна не
       прошла: саботаж ручки (-SabotageAtt) или битый argv дают ровно такую картину, а потолок
       при этом остался зелёным. Возвращает список находок; пустой - ногам можно верить. #>
    param([string]$dir)
    $hits = @()
    foreach ($name in 'top.jsonl', 'variants.jsonl') {
        $p = Join-Path $dir $name
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $rows = @(Get-Content -LiteralPath $p | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
        if (-not $rows.Count) { $hits += "${name} пуст: нога не снята ни одной строкой"; continue }
        $ok = @($rows | Where-Object { [int]$_.rc -eq 0 })
        if (-not $ok.Count) {
            $why = (($rows | ForEach-Object { $_.reason } | Sort-Object -Unique) -join ', ')
            $hits += "в ${name} $($rows.Count) ног и ни одной прошедшей (причины: $why)"
        }
    }
    return $hits
}

# --------------------------------------------------------------------------- режимы

$script:smokeWindow = 0

function Mode-SelfTest {
    # Проверка не должна состояться молча: посаженные входы обязаны дать ожидаемое,
    # а пустой вход - rc=2, а не «зелёный».
    $script:Ok = 0; $script:Bad = 0
    # 1) входы, при которых измерение не состоит, обязаны называться, а не падать молча.
    #    Присваивание только через $script:: иначе тень в локальной области функции
    #    дошла бы до Resolve-Kit, а тест проверял бы сам себя.
    $script:FailReasons.Clear(); Chk 'нет -KitDir -> null' { $old = $script:KitDir; $script:KitDir = ''
        try { Resolve-Kit -NeedGguf $false } finally { $script:KitDir = $old } } '<null>'
    $script:FailReasons.Clear(); Chk 'KitDir которого нет -> причина названа' {
        $old = $script:KitDir; $script:KitDir = 'Z:\no-such-kit'
        try { [void](Resolve-Kit -NeedGguf $false) } finally { $script:KitDir = $old }
        "$($script:FailReasons.Count)"
    } '1'
    $script:FailReasons.Clear(); Chk 'крошечный GGUF -> причина названа' {
        $tmp = New-Item -ItemType File -Path (Join-Path ([System.IO.Path]::GetTempPath()) ('empty-' + [guid]::NewGuid().ToString('N').Substring(0,8) + '.gguf')) -Force
        $oldK = $script:KitDir; $oldG = $script:Gguf; $oldO = $script:OutDir
        $script:KitDir = $env:TEMP; $script:Gguf = $tmp.FullName
        try { [void](Resolve-Kit) } finally { $script:KitDir = $oldK; $script:Gguf = $oldG; $script:OutDir = $oldO; Remove-Item -LiteralPath $tmp.FullName -Force }
        "$($script:FailReasons.Count -ge 1)"
    } 'True'
    # 2) разбор меры на посаженных строках движка
    $re = [regex]'bench\s+(\d+):\s+pp(\d+)\s+([0-9.]+)\s+tok/s,\s+tg(\d+)\s+([0-9.]+)\s+tok/s'
    Chk 'число строк бенча' { $re.Matches("bench 0: pp2048 1020.5 tok/s, tg64 40.1 tok/s`nbench 1: pp2048 1010.0 tok/s, tg64 39.8 tok/s`nbench 2: pp2048 1015.0 tok/s, tg64 40.5 tok/s").Count } 3
    Chk 'пустой вывод бенча даёт ноль повторов' { (Parse-Bench 'nothing').reps } 0
    $b = Parse-Bench "bench 0: pp2048 1000.0 tok/s, tg64 40.0 tok/s`nbench 1: pp2048 1200.0 tok/s, tg64 20.0 tok/s"
    $s = Stat-Set $b.pp
    Chk 'медиана pp' $s.median 1100.0
    Chk 'разброс pp, %' $s.spread_pct 20.0
    Chk 'медиана tg' { (Stat-Set $b.tg).median } 30.0
    Chk 'пустой набор -> медианы нет' { (Stat-Set @()).median } '<null>'
    Chk 'тёплых повторов мало - берутся все' "$($b.reps)/$($b.reps_total)" '2/2'
    # Живой вид с нашего стенда (128k): нулевой повтор холодный, 419.2 против 489.8/500.6.
    # По трём повторям разброс выходил 19.4 %, а на 96k - 53.9 %: порог «выше шума»
    # становился больше любого реального эффекта ноги, и приёмка не могла ничего найти.
    $b3 = Parse-Bench "bench 0: pp2048 419.2 tok/s, tg64 12.2 tok/s`nbench 1: pp2048 489.8 tok/s, tg64 15.8 tok/s`nbench 2: pp2048 500.6 tok/s, tg64 16.5 tok/s"
    Chk 'бенч: всего повторов' $b3.reps_total 3
    Chk 'бенч: взято тёплых повторов' $b3.reps 2
    Chk 'медиана pp без холодного повтора' { (Stat-Set $b3.pp).median } 495.2
    Chk 'разброс pp без холодного повтора, %' { (Stat-Set $b3.pp).spread_pct } 2.2
    Chk 'разброс по всем трём повторам = 19,4 %' { (Stat-Set @(419.2, 489.8, 500.6)).spread_pct } 19.4
    # 3) причины отказа различаются
    Chk 'причина: таймаут' { Split-Reason 1 $true '' '' } 'time'
    Chk 'причина: AV' { Split-Reason 1 $false 'CUDA illegal memory access' '' } 'av'
    Chk 'причина: OOM' { Split-Reason 1 $false 'strata-q36: not enough VRAM for 1 slots at a context of 229376' '' } 'oom'
    Chk 'причина: OOM (cannot fit)' { Split-Reason 1 $false 'a context of 229376 tokens cannot fit' '' } 'oom'
    # Первичник отказа по окну - context_fit.hpp:60-66 (гейт #5715): формулировка без слова
    # VRAM и без «cannot fit», поэтому до правки ступень падала как engine-rc-1.
    $fitLine = 'strata: a context of 163840 tokens does not fit on this graphics card: its ' +
               'conversation memory needs 1.34 GiB and only 1.30 GiB is free after the model. ' +
               'Start it again with a shorter context (158720 tokens fit here).'
    Chk 'причина: окно не влезает (гейт #5715)' { Split-Reason 1 $false $fitLine '' } 'ctx-fit'
    Chk 'факт: влезает окну столько-то токенов' { (Parse-EngineFacts $fitLine).fit_max_tokens } 158720
    Chk 'причина: неверный аргумент' { Split-Reason 2 $false '--att-mb takes 64 .. 512' '' } 'bad-arg'
    Chk 'причина: успех' { Split-Reason 0 $false '' '' } 'none'
    # 4) факты движка: окно после клампов и свободная память
    $f = Parse-EngineFacts 'strata-q36: context 98304 cells, prompt chunk 128, 2.13 GiB of VRAM free'
    Chk 'факт: принятое окно' $f.accepted_context 98304
    Chk 'факт: free VRAM' $f.vram_free_at_load_gib 2.13
    Chk 'факт: чанк' $f.prompt_chunk 128
    # 5) замена флага по имени, а не по позиции
    Chk 'замена флага по имени' { (Set-FlagArg @('--att-mb', '256', '--mtp', '0') '--mtp' '2') -join ' ' } '--att-mb 256 --mtp 2'
    Chk 'добавление флага' { (Set-FlagArg @('--mtp', '0') '--att-mb' '512') -join ' ' } '--mtp 0 --att-mb 512'
    Chk 'кавычки в Join-Argv' { Join-Argv @('a b', 'c') } '"a b" c'
    # 5b) кэш предсказания: второй вызов того же окна обязан отдать засеянный payload,
    #     не поднимая python (иначе лесенка платит цену recommend.py по числу ступеней)
    $script:RecCache = @{}; $script:RecHits = 0; $script:RecEngine = 'strata'
    $fakeRec = [pscustomobject]@{ basis = 'formula'; window = 98304
                                  launch = [pscustomobject]@{ config = [pscustomobject]@{ args = @('--max-context', '98304') } } }
    $script:RecCache['98304|g.gguf|hw.json|q4_0|strata'] = $fakeRec
    Chk 'кэш: отдаёт засеянный payload' (Get-Recommend $null 'hw.json' 98304 'g.gguf').window 98304
    Chk 'кэш: засчитан попаданием' $script:RecHits 1
    Chk 'кэш: другое окно не совпадает с ним же' { $script:RecCache.ContainsKey('65536|g.gguf|hw.json|q4_0|strata') } 'False'
    Chk 'кэш: ключ различает движки' { $script:RecCache.ContainsKey('98304|g.gguf|hw.json|q4_0|llama') } 'False'
    $script:LadderCache = @{ strata = @(65536, 98304) }
    Chk 'лесенка: из кэша, без вызова python (paths=null)' { (Get-EngineLadder $null 'strata') -join ',' } '65536,98304'
    # 5c) окно ВНЕ лесенки правил: нога мерит запрошенное окно, а правило берётся с ближайшей
    #     нижней ступени и получает метку в basis. На чужой 16 ГиБ это рабочий случай: лесенка
    #     прогона 128к-160к-192к-229к содержит 196608, которого нет в STRATA_RULES, а 229376
    #     лежит выше верхней ступени LLAMA_RULES (163840) - llama-нога без экстраполяции
    #     теряла половину интересующей машину области.
    $stLadder = @(65536, 81920, 98304, 131072, 163840, 229376)
    $llLadder = @(65536, 81920, 98304, 131072, 163840)
    Chk 'вне лесенки: пропуск 196608 закрывается ступенью 163840' (Split-OffLadder 196608 $stLadder) 163840
    Chk 'вне лесенки: 229376 для llama служит ступень 163840' (Split-OffLadder 229376 $llLadder) 163840
    Chk 'вне лесенки: над верхней ступенью база - верхняя' (Split-OffLadder 262144 $stLadder) 229376
    Chk 'вне лесенки: ступень самой лесенки не экстраполируется' (Split-OffLadder 131072 $stLadder) 0
    Chk 'вне лесенки: окно ниже первой ступени не экстраполируется' (Split-OffLadder 32768 $stLadder) 0
    Chk 'вне лесенки: пустая лесенка ничего не даёт' (Split-OffLadder 262144 @()) 0
    Chk 'вне лесенки: авто-вызов без окна не считается окном' (Split-OffLadder 0 $stLadder) 0
    Chk 'вне лесенки: порядок ступеней в лесенке не важен' (Split-OffLadder 100000 @(229376, 65536, 98304)) 98304
    $xRec = [pscustomobject]@{ basis = 'formula'; window = 229376
                               rule = [pscustomobject]@{ att_mb = 512; reserve_mib = 512 } }
    Chk 'вне лесенки: метка окна и basis переподписаны' {
        $x = Add-ExtrapolatedBasis $xRec 262144 229376
        "$($x.window)|$($x.basis)|$($x.rule.att_mb)" } '262144|extrapolated:229376|512'
    Chk 'вне лесенки: правило ступени-базы не переписано' {
        (Add-ExtrapolatedBasis $xRec 262144 229376).rule.reserve_mib } 512
    # 5c-3) лесенка прогона: -Windows дословно (пустой вход - вся лесенка правил движка),
    #       ступень ниже первой ступени правил - «проверка не состоялась» с причиной, а
    #       объявленное моделью окно - подсказка оператору, не молчаливая пятая нога.
    $oldWin = $script:Windows; $oldCtx = $script:ModelCtx; $oldLad = $script:LadderCache
    $script:LadderCache = @{ strata = $stLadder }
    $script:Windows = @('229376', '131072', '196608', '163840')
    Chk 'прогон: ступени сортированы и без дублей' { ((Get-RunLadder $null 'strata') -join ',') } '131072,163840,196608,229376'
    Chk 'прогон: ступени без правила остаются, а не отсекаются' { @(Get-RunLadder $null 'strata').Count } 4
    $script:Windows = @()
    Chk 'прогон: пустой вход берёт всю лесенку правил' {
        ((Get-RunLadder $null 'strata') -join ',') } '65536,81920,98304,131072,163840,229376'
    $script:Windows = @('32768'); $script:FailReasons.Clear()
    Chk 'прогон: ступень ниже лесенки правил - не состоялось с причиной' {
        $r = Get-RunLadder $null 'strata'
        "$($null -eq $r)|$(@($script:FailReasons).Count -ge 1)" } 'True|True'
    $script:Windows = @('131072', '229376'); $script:ModelCtx = 262144; $script:Warns.Clear()
    Chk 'прогон: окно модели - подсказка, ступеней не добавляется' {
        $r = Get-RunLadder $null 'strata'
        "$(($r -join ','))|$(@($script:Warns).Count)" } '131072,229376|1'
    $script:ModelCtx = 131072; $script:Warns.Clear()
    Chk 'прогон: модель внутри лесенки подсказки не даёт' {
        [void](Get-RunLadder $null 'strata'); @($script:Warns).Count } 0
    $script:Windows = $oldWin; $script:ModelCtx = $oldCtx; $script:LadderCache = $oldLad
    # 5d) вердикт по ногам: логика чистая (Get-VariantsPlan), поэтому принимается на подставных
    #     ногах без прогона движка. Здесь ровно то, за чем ноги и мерятся - какие флаги ставить.
    $leg = { param($a, $b, $n, $m, $pp, $tg, $rc)
             [pscustomobject]@{ att_mb = $a; vram_reserve_mib = $b; super_chunk = $n; mtp = $m
                                window = 131072; pp_tok_s = $pp; tg_tok_s = $tg; rc = $rc } }
    $vRows = @(& $leg 256 512 8 0 100 10 0; & $leg 256 512 8 0 100 10 0;
               & $leg 128 512 8 0 112 10 0; & $leg 128 512 8 0 112 10 0;
               & $leg 256 512 8 2 80 8 0;   & $leg 256 512 8 2 80 8 0;
               & $leg 256 1024 8 0 101 10 0; & $leg 256 1024 8 0 101 10 0;
               & $leg 256 512 4 0 0 0 2;    & $leg 128 1024 8 0 90 9 0)
    Chk 'вердикт ног: порог = max(3 %, разброс базиса)' { (Get-VariantsPlan $vRows @(256, 512, 8, 0)).threshold_pct } 3
    Chk 'вердикт ног: решение по каждой ручке' {
        ((Get-VariantsPlan $vRows @(256, 512, 8, 0)).verdicts |
         ForEach-Object { "$($_.knob)=$($_.value):$($_.decision)" }) -join ' '
    } 'att_mb=128:accept mtp=2:reject vram_reserve_mib=1024:noise super_chunk=4:no-data'
    Chk 'вердикт ног: в итоговые флаги берётся только принято' {
        (Get-VariantsPlan $vRows @(256, 512, 8, 0)).best_vals -join ',' } '128,512,8,0'
    # Окно в каждой строке вердикта - не украшение: read_bundle.py сверяет решение по ручке
    # с базисом этого же окна и без поля join-ить таблицу с файлом нечем.
    Chk 'вердикт ног: каждая строка несёт окно' {
        ((Get-VariantsPlan $vRows @(256, 512, 8, 0)).verdicts | ForEach-Object { $_.window } |
         Sort-Object -Unique) -join ',' } '131072'
    Chk 'вердикт ног: нога с двумя ручками сразу не сравнение' {
        (Get-VariantsPlan $vRows @(256, 512, 8, 0)).skipped -join ';' } '128|1024|8|0 (2 ручек сразу)'
    Chk 'вердикт ног: без базисной ноги сравнение не состоится' {
        $p = Get-VariantsPlan @(& $leg 64 512 8 0 100 10 0) @(256, 512, 8, 0)
        "$($p.ok)|$($p.why)" } 'False|базисная нога (правило комплекта на этом окне) не снята - сравнивать ноги не с чем'
    # Печать - то, ради чего вердикт вообще сделан (на чужой машине человек читает консоль,
    # а не JSON), поэтому проверяется end-to-end: та же функция, настоящий verdict.txt и
    # настоящий variants-verdict.json, только OutDir подменён на временный каталог.
    Chk 'вердикт ног: итоговая строка ложится в verdict.txt, JSON с ногами' {
        $tmpOut = Join-Path ([System.IO.Path]::GetTempPath()) ('p572v-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        New-Item -ItemType Directory -Path $tmpOut -Force | Out-Null
        $oldO = $script:OutDir
        $script:OutDir = $tmpOut
        $rec = [pscustomobject]@{ rule = [pscustomobject]@{ att_mb = 256; reserve_mib = 512; super_chunk = 8; mtp = 0 } }
        try { $vrc = Write-VariantsVerdict $vRows $rec 131072 } finally { $script:OutDir = $oldO }
        $vtxt = Join-Path $tmpOut 'verdict.txt'
        $vjson = Join-Path $tmpOut 'variants-verdict.json'
        $v = $(if (Test-Path -LiteralPath $vtxt) { (Get-Content -LiteralPath $vtxt -Raw).Trim() } else { 'нет verdict.txt' })
        $n = $(if (Test-Path -LiteralPath $vjson) { @((Get-Content -LiteralPath $vjson -Raw) | ConvertFrom-Json).Count } else { -1 })
        Remove-Item -LiteralPath $tmpOut -Recurse -Force
        "$vrc|$v|ног в json=$n"
    } '0|variants: window=131072 base=256|512|8|0 best=128|512|8|0 threshold_pct=3|ног в json=4'
    # Вердикт по ручкам - такая же мера, как JSONL: если его нет в index.json, читатель бандла
    # не отличит «ноги не снимали» от «ноги сняты, а итог не записан».
    Chk 'индекс бандла: вердиктные носители перечислены наравне с JSONL' {
        $tmpOut = Join-Path ([System.IO.Path]::GetTempPath()) ('p572i-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        New-Item -ItemType Directory -Path $tmpOut -Force | Out-Null
        $oldO = $script:OutDir
        $script:OutDir = $tmpOut
        try { Write-JsonIndex } finally { $script:OutDir = $oldO }
        $i = Get-Content -LiteralPath (Join-Path $tmpOut 'index.json') -Raw | ConvertFrom-Json
        $miss = @('variants-summary.json', 'variants-verdict.json', 'verdict.txt') |
                Where-Object { -not ($i.PSObject.Properties.Name -contains $_) }
        Remove-Item -LiteralPath $tmpOut -Recurse -Force
        if ($miss) { "нет в индексе: $($miss -join ',')" } else { 'все три носителя в индексе' }
    } 'все три носителя в индексе'
    # Имя зонда от правки к правке одно и то же, поэтому без хэша в MANIFEST ссылка
    # «носитель писан прежней версией зонда» необоронима.
    Chk 'MANIFEST: зонд подписан байтами и хэшем своего файла' {
        $i = Get-ProbeIdentity
        "$($i.bytes -gt 0)|$($i.sha16 -match '^[0-9a-f]{16}$')"
    } 'True|True'
    # 6) гейт отпечатков стенда: ловит посаженное, молчит на чистом
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-selftest-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    Ensure-Dir $tmp
    Set-Content -LiteralPath (Join-Path $tmp 'bad.json') -Value '{"x":"see C:\\Projects\\Strata-3060Ti\\engine"}' -Encoding UTF8
    Chk 'гейт ловит отпечаток стенда' { @(Test-NoStandPaths $tmp).Count -ge 1 } 'True'
    Set-Content -LiteralPath (Join-Path $tmp 'bad.json') -Value '{"x":"logs/strata-att-w65536-p1.log","d":"D:\\somewhere\\model.gguf"}' -Encoding UTF8
    Chk 'гейт молчит на чужом пути' { @(Test-NoStandPaths $tmp).Count } 0
    # саботаж-контроль ко славэшному виду: лог движка пишет путь ОДИНАРНЫМ слэшем, JSON -
    # двойным. Без нормализации этот вход гейт пропускал бы молча (проверено на мерке).
    Set-Content -LiteralPath (Join-Path $tmp 'engine.txt') -Value 'arena C:\tmp\spill and glm\scripts\run.py' -Encoding UTF8
    Chk 'гейт видит одинарный слэш в логе' { @(Test-NoStandPaths $tmp).Count } 1
    Chk 'жёсткая находка - именно наш путь, а не чужой временный каталог' { @(Test-NoStandPaths $tmp)[0] -match 'glm\\scripts' } 'True'
    Chk 'мягкая метка снята отдельным списком (C:\tmp чужого пользователя)' { @(Test-NoStandPaths $tmp -Marks $SOFT_TMP_MARKS).Count } 1
    # 6c) цепочка режимов: порядок фиксирован, -All собирает полную меру одной командой,
    #     а код возврата обязан хранить «не состоялось» отдельно от «находка».
    Chk 'режимы: -Variants раньше -Ceiling всё равно ставится после него' {
        (Get-ModeList -Want @('variants', 'ceiling') -Engine 'strata') -join ',' } 'ceiling,variants'
    Chk 'режимы: -All без llama, когда движок только strata' {
        (Get-ModeList -Want @() -Engine 'strata' -All) -join ',' } 'ceiling,variants,smoke,bundle'
    Chk 'режимы: -All с llama на -Engine both' {
        (Get-ModeList -Want @() -Engine 'both' -All) -join ',' } 'ceiling,variants,llama,smoke,bundle'
    Chk 'режимы: дубль -All и -Ceiling не даёт второй ceiling' {
        (Get-ModeList -Want @('ceiling') -Engine 'strata' -All) -join ',' } 'ceiling,variants,smoke,bundle'
    Chk 'код: пустой прогон - это «не состоялось», а не ноль' { Get-WorstRc @() } 2
    Chk 'код: несостоявшаяся мера старше находки' { Get-WorstRc @(0, 1, 2) } 2
    Chk 'код: находка старше нуля' { Get-WorstRc @(0, 1) } 1
    Chk 'код: все режимы сняты' { Get-WorstRc @(0, 0) } 0
    # 6a2) скалярность кода режима. 15.11 на RTX 5080 режим ног вернул @(1,1) - код вердикта
    #      утёк в вывод вместе с собственным return, - и прежний `[int]` в редукторе бросил
    #      исключение посреди цепочки. Мера не состоявшейся проверки обязана читаться как rc=2
    #      с причиной, а не как падение зонда: после падения llama-нога и упаковка бандла
    #      не выполнялись, и часы съёмки оставались без архива.
    Chk 'код режима: одиночное значение проходит как есть' { Get-ModeRc 1 } 1
    Chk 'код режима: одиночное значение в массиве тоже проходит' { Get-ModeRc @(2) } 2
    Chk 'код режима: два значения - не состоялось, а не исключение' { Get-ModeRc @(1, 1) } 2
    Chk 'код режима: у двух значений названа причина' {
        $before = @($script:FailReasons).Count
        $null = Get-ModeRc @(1, 1)
        $after = @($script:FailReasons)
        "$($after.Count -gt $before)|$(if ($after.Count) { $after[-1] -match 'вернул 2 значения' } else { 'False' })"
    } 'True|True'
    Chk 'код режима: ноль значений - не состоялось (режим забыл вернуть код)' { Get-ModeRc @() } 2
    Chk 'код режима: нечисловое значение - не состоялось' { Get-ModeRc 'снято' } 2
    Chk 'код режима: значение вне 0/1/2 - не состоялось' { Get-ModeRc 7 } 2
    $script:FailReasons.Clear()
    # 6b) гейт ног: бандл, где ни одна нога не прошла, не имеет права быть зелёным. Ровно
    #     такую картину даёт саботаж ручки (-SabotageAtt): потолок цел, все ноги с rc != 0.
    Set-Content -LiteralPath (Join-Path $tmp 'variants.jsonl') -Encoding UTF8 -Value @(
        '{"label":"arm-att","rc":2,"reason":"bad-arg"}',
        '{"label":"arm-att-low","rc":2,"reason":"bad-arg"}')
    Chk 'ноги: ни одна не прошла - находка есть' { @(Test-LegFiles $tmp).Count } 1
    Chk 'ноги: причина отказа попала в текст находки' { @(Test-LegFiles $tmp)[0] -match 'bad-arg' } 'True'
    Set-Content -LiteralPath (Join-Path $tmp 'variants.jsonl') -Encoding UTF8 -Value @(
        '{"label":"arm-att","rc":2,"reason":"bad-arg"}',
        '{"label":"arm-att-low","rc":0,"reason":"none"}')
    Chk 'ноги: одна прошла - находок нет' { @(Test-LegFiles $tmp).Count } 0
    Set-Content -LiteralPath (Join-Path $tmp 'variants.jsonl') -Value '' -Encoding UTF8
    Chk 'ноги: пустой файл - находка есть' { @(Test-LegFiles $tmp).Count } 1
    Remove-Item -LiteralPath (Join-Path $tmp 'variants.jsonl') -Force
    Chk 'ноги: файла нет - не находка (ноги не снимались)' { @(Test-LegFiles $tmp).Count } 0
    Remove-Item -LiteralPath $tmp -Recurse -Force
    # 7) две формы строки запуска Страты. Комплект отдалённого прогона (15.11, RTX 5080)
    #    выдаёт веб-форму: launch.args = python serve\server.py …, а аргументы движка живут
    #    в launch.config.args (recommend.py:311, читает их engine_argv - recommend.py:363).
    #    Прежний разбор брал launch.args и терял --native: лесенка падала «проверка не
    #    состоялась» на первой же ступени, не дойдя до движка.
    $ggufHere = $PSCommandPath
    $recNew = [pscustomobject]@{ launch = [pscustomobject]@{
            exe = 'kit\runtime\python\python.exe'
            args = @('kit\runtime\python\python.exe', 'serve\server.py', '--engine', 'strata',
                     '--config', 'run\strata.json', '--host', '127.0.0.1', '--port', '8082')
            config = [pscustomobject]@{ exe = 'bin\strata-q36.exe'
                                        args = @('--native', $ggufHere, '--max-context', '229376',
                                                '--att-mb', '256') } } }
    $recOld = [pscustomobject]@{ launch = [pscustomobject]@{
            exe = 'bin\strata-q36.exe'
            args = @('bin\strata-q36.exe', '--native', $ggufHere, '--max-context', '131072') } }
    Chk 'argv: веб-форма берёт аргументы движка из config.args' { (Get-LegArgv $recNew) -join ' ' } `
        "--native $ggufHere --max-context 229376 --att-mb 256"
    Chk 'argv: старая форма теряет имя бинарника' { (Get-LegArgv $recOld) -join ' ' } `
        "--native $ggufHere --max-context 131072"
    Chk 'гейт argv: веб-форма проходит как годная к запуску' { Test-LegArgv (Get-LegArgv $recNew) } ''
    Chk 'гейт argv: серверная строка без config.args отвергнута по имени' {
        Test-LegArgv (Get-LegArgv ([pscustomobject]@{ launch = [pscustomobject]@{ args = $recNew.launch.args } }))
    } 'в argv нет --native с путём GGUF: kit\runtime\python\python.exe serve\server.py --engine strata --config run\strata.json --host 127.0.0.1 --port 8082'
    Chk 'гейт argv: модель из предсказания обязан читать вызывающий' {
        Test-LegArgv @('--native', 'Z:\no-such-model.gguf')
    } 'модель из предсказания не читается: Z:\no-such-model.gguf'
    # 8) съёмка хэша с занятого файла. Get-FileHash открывает на FileShare.Read и бросает
    #    исключение на логе, который всё ещё дописывает живой движок, - на удалённом прогоне
    #    это обрывало -Bundle и бандл не уезжал вообще. Устойчивая версия обязана вернуть null.
    $tl = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-hash-' + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.log')
    Set-Content -LiteralPath $tl -Value 'row' -Encoding UTF8
    Chk 'хэш свободного файла совпадает с Get-FileHash' {
        (Get-FileSha256 $tl) -eq (Get-FileHash -LiteralPath $tl -Algorithm SHA256).Hash.ToLower() } 'True'
    Chk 'хэш занятого файла - null, а не исключение' {
        $fs = [System.IO.File]::Open($tl, 'Open', 'ReadWrite', 'None')
        try { $got = Get-FileSha256 $tl } finally { $fs.Dispose() }
        if ($null -eq $got) { 'null' } else { "получен хэш: $got" }
    } 'null'
    Chk 'хэша нет -> sha256_16 предсказания тоже нет, а не опечатка в строке' {
        $h = Get-FileSha256 'Z:\no-such-file.bin'
        if ($h) { "хэш снят там, где файла нет: $h" } else { 'null' }
    } 'null'
    Remove-Item -LiteralPath $tl -Force
    # 9) упаковка, которая не гибнет на занятом файле. На удалённом прогоне -Bundle писал
    #     MANIFEST и падал на Compress-Archive: архива нет, дорогой замер потерян. Здесь
    #     ровно тот же класс: занятое состояние обязано стоить отсутствия ОДНОГО файла в
    #     архиве и находки, а не всего бандла.
    $tz = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-zip-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    Ensure-Dir (Join-Path $tz 'logs')
    Set-Content -LiteralPath (Join-Path $tz 'ceiling.jsonl') -Value '{"rc":0}' -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $tz 'MANIFEST.json') -Value '{}' -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $tz 'logs\live.err.log') -Value 'row' -Encoding UTF8
    $zt = Join-Path (Split-Path $tz -Parent) ((Split-Path $tz -Leaf) + '.zip')
    Chk 'архив: обычный прогон собрал всё, включая MANIFEST' {
        $d = @(New-TolerantZip -dir $tz -zipPath $zt)
        $names = @(Get-ZipNames $zt)
        "$($d.Count)|$(@($names | Where-Object { $_ -in @('ceiling.jsonl', 'MANIFEST.json', 'logs/live.err.log') }).Count)"
    } '0|3'
    Chk 'архив: это настоящий zip, а не tar под расширением .zip' {
        $b = [System.IO.File]::ReadAllBytes($zt)
        $head = [System.Text.Encoding]::ASCII.GetString($b[0..1])
        $tail = ($b[($b.Length - 22)..($b.Length - 19)] | ForEach-Object { $_.ToString('x2') }) -join ''
        "$head|$tail"
    } 'PK|504b0506'
    Chk 'архив: занятое состояние стоит одного файла, а не всего бандла' {
        $h = [System.IO.File]::Open((Join-Path $tz 'logs\live.err.log'), 'Open', 'ReadWrite', 'None')
        try { $d = @(New-TolerantZip -dir $tz -zipPath $zt) }
        finally { $h.Dispose() }
        $names = @(Get-ZipNames $zt)
        "$($d.Count)|$(@($names | Where-Object { $_ -eq 'logs/live.err.log' }).Count)|$(@($names | Where-Object { $_ -in @('ceiling.jsonl', 'MANIFEST.json') }).Count)"
    } '1|0|2'
    Chk 'архив: заранее названный пропуск не считается потерей' {
        $h = [System.IO.File]::Open((Join-Path $tz 'logs\live.err.log'), 'Open', 'ReadWrite', 'None')
        try { $d = @(New-TolerantZip -dir $tz -zipPath $zt -skip @('logs/live.err.log')) }
        finally { $h.Dispose() }
        $names = @(Get-ZipNames $zt)
        "$($d.Count)|$(@($names | Where-Object { $_ -eq 'logs/live.err.log' }).Count)|$(@($names | Where-Object { $_ -in @('ceiling.jsonl', 'MANIFEST.json') }).Count)"
    } '0|0|2'
    Remove-Item -LiteralPath $zt -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $tz -Recurse -Force
    Say ''
    Say ("selftest kit572: проверок={0} провалено={1}" -f ($script:Ok + $script:Bad), $script:Bad)
    if (($script:Ok + $script:Bad) -eq 0) { Say '[FAIL] проверка не состоялась: ноль проверок'; return 2 }
    return $(if ($script:Bad) { 1 } else { 0 })
}

function Mode-Plan {
    $paths = Resolve-Kit
    if (-not $paths) { return 2 }
    $hw = Get-HardwareFile $paths
    if (-not $hw) { return 2 }
    $script:RecEngine = 'strata'
    # model.json + recommend.json снимаются здесь же: авто-вызов без --window - единственный
    # носитель classification (на asked-пути этого ключа нет, проверено на подмене 16 ГиБ),
    # а без него колонка class пуста на каждой ступени.
    if (-not (Write-CoreFiles $paths $hw)) { return 2 }
    $ladder = Get-RunLadder $paths 'strata'
    if (-not $ladder) { return 2 }
    $rows = @()
    foreach ($w in ($ladder | Sort-Object)) {
        $r = Get-Recommend $paths $hw ([int]$w) $Gguf
        if (-not $r) { return 2 }
        $arms = Get-StrataArms $r
        $rows += [pscustomobject]@{ window = [int]$w; engine = [string]$r.engine
                                    basis = [string]$r.basis; class = $script:KitClass
                                    fits = [bool]$r.fits
                                    rule = [pscustomobject]@{ att_mb = [int]$r.rule.att_mb
                                                              reserve_mib = [int]$r.rule.reserve_mib
                                                              super_chunk = [int]$r.rule.super_chunk
                                                              mtp = [int]$r.rule.mtp }
                                    strata_arms = @($arms | ForEach-Object { "$($_[0]):att$($_[1]) res$_[2] N$_[3] mtp$_[4]" }) }
    }
    $rows | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $OutDir 'plan.json') -Encoding UTF8
    Say "план: $($rows.Count) ступеней, лесенка = $($ladder -join ', '); класс машины по комплекту = '$($script:KitClass)' (пусто = классификатор не назвал)"
    foreach ($x in $rows) {
        Say ("  {0,-7} att{1,-4} res{2,-5} N{3} mtp{4}  basis={5}  ног={6}" -f `
             $x.window, $x.rule.att_mb, $x.rule.reserve_mib, $x.rule.super_chunk, $x.rule.mtp,
             $x.basis, $x.strata_arms.Count)
    }
    Say 'движок НЕ запускался: это только план.'
    return 0
}

function Mode-Ceiling {
    $paths = Resolve-Kit
    if (-not $paths) { return 2 }
    $hw = Get-HardwareFile $paths
    if (-not $hw) { return 2 }
    $script:RecEngine = 'strata'
    # Бандл без model.json/recommend.json не отвечает на «та ли это модель» и «что комплект
    # предсказал до правок» - снимаем их до первой ноги, а не в -Bundle.
    if (-not (Write-CoreFiles $paths $hw)) { return 2 }
    # Подниматься надо по лесенке прогона (128к-160к-192к-229к, ступени вне правил - с
    # экстраполированным правилом и меткой в basis), а не по предсказанному комплекту
    # максимуму: формула обязана быть проверена живым прогоном, иначе зонд ничего не
    # добавляет к docs.
    $ladder = Get-RunLadder $paths 'strata'
    if (-not $ladder) { return 2 }
    $dst = Join-Path $OutDir 'ceiling.jsonl'
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    $script:CeilingRows = @()
    $lastOk = 0
    foreach ($w in ($ladder | Sort-Object)) {
        $rec = Get-Recommend $paths $hw ([int]$w) $Gguf
        if (-not $rec) { return 2 }
        $rule = $rec.rule
        # Непригодная форма запуска - это «проверка не состоялась» (rc=2), а не отказ ступени:
        # иначе лесенка из шести ступеней превратится в шесть молчаливых «отклонено».
        $bad = Test-LegArgv (Get-LegArgv $rec)
        if ($bad) { Fail "предсказание комплекта непригодно для запуска: $bad"; Write-JsonIndex; return 2 }
        $row = Invoke-StrataLeg $paths $rec 'ceiling' ([int]$w) ([int]$rule.att_mb) ([int]$rule.reserve_mib) `
                                ([int]$rule.super_chunk) ([int]$rule.mtp) 1
        $script:CeilingRows += $row
        Write-Line $dst $row
        Say ("  окно {0,-7} rc={1} reason={2,-9} pp={3,-8} tg={4,-7} принятый ctx={5,-7} free VRAM={6}" -f `
             $w, $row.rc, $row.reason, $row.pp_tok_s, $row.tg_tok_s, $row.accepted_context,
             $row.vram_free_at_load_gib)
        if ($row.rc -eq 0 -and $row.pp_tok_s) { $lastOk = [int]$w }
        else {
            # Отказ без числа бесполезен: движок сам говорит, какое окно ещё влезает, и это
            # единственный честный кандидат на «потолок между ступенями».
            $adv = $(if ($row.fit_max_tokens) { ", движок даёт влезть окну $($row.fit_max_tokens)" } else { '' })
            Say "    ступень $w отклонена: $($row.reason)$adv"
            break
        }
    }
    if ($lastOk -eq 0) { Fail 'потолок не найден: ни одна ступень лесенки не прошла'
        Write-JsonIndex; return 1 }
    $script:TopWindow = $lastOk
    $script:BelowWindow = 0
    foreach ($w in ($ladder | Sort-Object -Descending)) { if ([int]$w -lt $lastOk) { $script:BelowWindow = [int]$w; break } }
    Say "потолок Страты = $lastOk (ступенью ниже = $BelowWindow)"
    Write-CeilingVerdict
    # Mode-Top вызван ради побочного эффекта ($script:TopRows и окно в файлах), а не ради кода:
    # без присваивания любой его вывод стал бы значением режима ceiling (та же протечка, что
    # у вердикта ног ниже).
    if (-not $CeilingOnly) { $null = Mode-Top $paths $hw }
    Write-JsonIndex
    return $(if ($script:CeilingRows | Where-Object { $_.rc -ne 0 }) { 1 } else { 0 })
}

function Write-CeilingVerdict {
    $txt = "ceiling: window=$script:TopWindow below=$script:BelowWindow engine=$Engine ladder=$(($script:CeilingRows | ForEach-Object { $_.window }) -join ',')"
    Add-Content -LiteralPath (Join-Path $OutDir 'verdict.txt') -Value $txt -Encoding UTF8
}

function Get-ProbeIdentity {
    <# Версия зонда, подписываемая в MANIFEST. Имя файла от правки к правке не меняется, поэтому
       «носитель писан прежней версией зонда» без хэша необоронимо: приёмка видит только отсутствие
       носителя и не может отличить старую копию зонда от режима, который просто не запускали.
       Пустые поля - законный исход (прогон из stdin), их читатель трактует как «не подписана». #>
    $p = $script:ProbeSelfPath
    if (-not $p -or -not (Test-Path -LiteralPath $p)) {
        return [pscustomobject]@{ bytes = $null; sha16 = $null }
    }
    [pscustomobject]@{ bytes = (Get-Item -LiteralPath $p).Length
                       sha16 = $(if (Get-FileSha256 $p) { (Get-FileSha256 $p).Substring(0, 16) } else { $null }) }
}

function Write-JsonIndex {
    # Что снято, а что нет - по факту файлов, иначе «отсутствует» читают как «ноль».
    # Вердиктные носители в этом списке наравне с JSONL: «лучшие параметры» - тоже мера,
    # и её отсутствие должно быть прочитано как «не снималось», а не как «ноль ручек».
    $names = 'hardware.json', 'model.json', 'recommend.json', 'plan.json', 'ceiling.jsonl',
             'top.jsonl', 'variants.jsonl', 'variants-summary.json', 'variants-verdict.json',
             'verdict.txt', 'llama-top.json', 'smoke.json', 'smoke-bench.json',
             'index.json', 'MANIFEST.json'
    $rows = [ordered]@{}
    foreach ($n in $names) {
        $p = Join-Path $OutDir $n
        if (Test-Path -LiteralPath $p) {
            $fi = Get-Item -LiteralPath $p
            $rows[$n] = $(if ($n -like '*.jsonl') { @{ bytes = $fi.Length; rows = @(Get-Content -LiteralPath $p).Count } }
                          else { @{ bytes = $fi.Length } })
        } else { $rows[$n] = 'NOT MEASURED' }
    }
    $rows | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutDir 'index.json') -Encoding UTF8
}

function Mode-Top {
    param($paths, $hw)
    $script:RecEngine = 'strata'
    $dst = Join-Path $OutDir 'top.jsonl'
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    $wins = @($script:TopWindow) + $(if ($script:BelowWindow) { @($script:BelowWindow) } else { @() })
    $rows = @()
    foreach ($w in $wins) {
        $rec = Get-Recommend $paths $hw ([int]$w) $Gguf
        if (-not $rec) { return }
        $rule = $rec.rule
        for ($i = 1; $i -le [Math]::Max(1, $Passes); $i++) {
            $r = Invoke-StrataLeg $paths $rec 'top' ([int]$w) ([int]$rule.att_mb) ([int]$rule.reserve_mib) `
                                  ([int]$rule.super_chunk) ([int]$rule.mtp) $i
            $rows += $r; Write-Line $dst $r
            Say ("  top w{0} pass{1}: pp={2} ({3} %) tg={4} ({5} %) reps={6}" -f `
                 $w, $i, $r.pp_tok_s, $r.pp_spread_pct, $r.tg_tok_s, $r.tg_spread_pct, $r.pp_reps)
        }
    }
    $script:TopRows = $rows
}

function Mode-Variants {
    $paths = Resolve-Kit
    if (-not $paths) { return 2 }
    $script:RecEngine = 'strata'
    $hw = Get-HardwareFile $paths
    if (-not $hw) { return 2 }
    if (-not $script:TopWindow) {
        $c = Join-Path $OutDir 'ceiling.jsonl'
        if (-not (Test-Path -LiteralPath $c)) { Fail 'нет ceiling.jsonl: сначала -Ceiling (ноги мерятся только на потолке)'; return 2 }
        $ok = (Get-Content -LiteralPath $c | ForEach-Object { $_ | ConvertFrom-Json } |
               Where-Object { $_.rc -eq 0 } | Sort-Object window -Descending | Select-Object -First 1)
        if (-not $ok) { Fail 'в ceiling.jsonl нет ни одной прошедшей ступени'; return 2 }
        $script:TopWindow = [int]$ok.window
    }
    $rec = Get-Recommend $paths $hw $script:TopWindow $Gguf
    if (-not $rec) { return 2 }
    $arms = Get-StrataArms $rec
    $dst = Join-Path $OutDir 'variants.jsonl'
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    $rows = @()
    # Перемежение по повторам (A,B,A,B): порядок ног против дрейфа температуры и кэша.
    for ($i = 1; $i -le [Math]::Max(1, $Passes); $i++) {
        foreach ($a in $arms) {
            $r = Invoke-StrataLeg $paths $rec "arm-$($a[0])" $script:TopWindow ([int]$a[1]) ([int]$a[2]) `
                                  ([int]$a[3]) ([int]$a[4]) $i
            $rows += $r; Write-Line $dst $r
            Say ("  w{0} pass{1} {2,-10} att={3,-4} res={4,-5} N={5} mtp={6}: pp={7,-8} tg={8,-7} rc={9} {10}" -f `
                 $script:TopWindow, $i, $a[0], $a[1], $a[2], $a[3], $a[4], $r.pp_tok_s, $r.tg_tok_s,
                 $r.rc, $r.reason)
        }
    }
    # Вердикт по ноге: медиана повторов против базиса, с порогом по шуму самого базиса.
    $base = $rows | Where-Object { $_.label -like 'arm-att-low*' } | Sort-Object window | Select-Object -First 1
    $table = @()
    foreach ($name in ($rows | ForEach-Object { $_.label } | Sort-Object -Unique)) {
        $g = @($rows | Where-Object { $_.label -eq $name })
        $pp = Stat-Set ($g | ForEach-Object { $_.pp_tok_s } | Where-Object { $_ })
        $tg = Stat-Set ($g | ForEach-Object { $_.tg_tok_s } | Where-Object { $_ })
        $table += [pscustomobject]@{ arm = $name; n = $g.Count; pp_tok_s = $pp.median
                                     pp_spread_pct = $pp.spread_pct; tg_tok_s = $tg.median
                                     tg_spread_pct = $tg.spread_pct
                                     vram_free_at_load_gib = $g[0].vram_free_at_load_gib }
    }
    $table | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutDir 'variants-summary.json') -Encoding UTF8
    # Код вердикта забрать в переменную. Голый вызов на прогоне 15.11 (RTX 5080) уронил в вывод
    # режима ещё и свою единицу (ни одна ручка не вышла за порог), и вместе с собственным
    # return режим отдал два значения: редуктор кодов падал на приведении массива к Int32,
    # llama-нога и упаковка бандла не выполнялись, а вся Страта часового съёмки оставалась
    # без архива.
    $vrc = Write-VariantsVerdict $rows $rec $script:TopWindow
    Write-JsonIndex
    $spreadBad = $false
    if ($base -and ($table | Where-Object { $_.pp_spread_pct -gt 10 })) {
        Say '[находка] разброс повторов выше 10 % - цифра не замер, а гипотеза'
        $spreadBad = $true
    }
    return $(if ($vrc -eq 1 -or $spreadBad) { 1 } else { 0 })
}

function Get-VariantsPlan {
    param($rows, [int[]]$ruleVals)
    <# Чистая логика вердикта - без печати и файлов, поэтому она проверяется контролем
       -SelfTest на подставных ногах: живого прогона движка для этого не нужно.
       Группировка по кортежу ручек, а не по метке ноги: метка у пары общая ('super', 'mtp'),
       и по метке две ступеньки одной ручки слились бы в одну медиану. #>
    $names = @('att_mb', 'vram_reserve_mib', 'super_chunk', 'mtp')
    $tupleOf = { param($r) (@([int]$r.att_mb, [int]$r.vram_reserve_mib, [int]$r.super_chunk, [int]$r.mtp)) -join '|' }
    $baseTuple = $ruleVals -join '|'
    $bPass = @($rows | Where-Object { $_.rc -eq 0 -and (& $tupleOf $_) -eq $baseTuple })
    $bpp = Stat-Set @($bPass | ForEach-Object { $_.pp_tok_s })
    $btg = Stat-Set @($bPass | ForEach-Object { $_.tg_tok_s })
    if (-not $bpp.median) {
        return [pscustomobject]@{ ok = $false
                                  why = 'базисная нога (правило комплекта на этом окне) не снята - сравнивать ноги не с чем' }
    }
    # Порог - шум самого базиса (разброс его повторов), но не меньше 3 %: иначе «улучшение»
    # размером с разницу двух повторов базиса было бы принято как замер.
    $thr = [Math]::Max(3.0, $(if ($bpp.spread_pct) { $bpp.spread_pct } else { 0 }))
    $bestVals = @($ruleVals)
    $bestGain = @{}
    $verdicts = @()
    $skipped = @()
    # Группы собирает ручной словарь, а не Group-Object -Property {…}: скриптблок в -Property
    # здесь получает не объект (проверено контролем 5d: все ноги сваливались в группу
    # «0|0|0|0»), а порядок первого появления нужен, чтобы печать шла att, mtp, reserve, super.
    $byTuple = [ordered]@{}
    foreach ($r in $rows) {
        $t = & $tupleOf $r
        if (-not $byTuple.Contains($t)) { $byTuple[$t] = @() }
        $byTuple[$t] += $r
    }
    foreach ($name in @($byTuple.Keys | Where-Object { $_ -ne $baseTuple })) {
        $g = @($byTuple[$name])
        $t = @($name -split '\|' | ForEach-Object { [int]$_ })
        $diff = @()
        for ($i = 0; $i -lt $t.Count; $i++) { if ($t[$i] -ne $ruleVals[$i]) { $diff += $i } }
        if ($diff.Count -ne 1) { $skipped += "$name ($($diff.Count) ручек сразу)"; continue }
        $k = $diff[0]
        $ok = @($g | Where-Object { $_.rc -eq 0 })
        $pp = Stat-Set @($ok | ForEach-Object { $_.pp_tok_s })
        $tg = Stat-Set @($ok | ForEach-Object { $_.tg_tok_s })
        $dp = $null
        $dt = $null
        if ($pp.median) {
            $dp = [Math]::Round(100.0 * ($pp.median - $bpp.median) / $bpp.median, 1)
            if ($tg.median -and $btg.median) { $dt = [Math]::Round(100.0 * ($tg.median - $btg.median) / $btg.median, 1) }
        }
        $dec = $(if (-not $dp) { 'no-data' }
                 elseif ($dp -gt $thr) { 'accept' }
                 elseif ($dp -lt (-1 * $thr)) { 'reject' }
                 else { 'noise' })
        $verdicts += [pscustomobject]@{ knob = $names[$k]; knob_index = $k
                                        base_value = $ruleVals[$k]; value = $t[$k]
                                        pp_tok_s = $pp.median; pp_delta_pct = $dp
                                        tg_tok_s = $tg.median; tg_delta_pct = $dt
                                        # Окно в строке вердикта нужно стороне бандла: read_bundle.py
                                        # сверяет решение по ручке с базисом того же окна, а без
                                        # поля ему нечем join-нуть свою таблицу и этот файл.
                                        window = $g[0].window
                                        threshold_pct = $thr; decision = $dec; legs = $g.Count }
        if ($dec -eq 'accept' -and (-not $bestGain.ContainsKey($k) -or $dp -gt $bestGain[$k])) {
            $bestGain[$k] = $dp
            $bestVals[$k] = $t[$k]
        }
    }
    return [pscustomobject]@{ ok = $true; why = ''; base_tuple = $baseTuple
                              base_pp = $bpp.median; base_pp_spread_pct = $bpp.spread_pct
                              base_tg = $btg.median; threshold_pct = $thr
                              verdicts = $verdicts; best_vals = $bestVals; skipped = $skipped }
}

function Write-VariantsVerdict($rows, $rec, [int]$window) {
    # Печать обязательна: на чужой машине с консоли должны быть видны и максимальное окно, и
    # лучшие значения флагов, иначе ответ лежит в variants-summary.json, который там никто не
    # открывает, а человек уносит с ПК «зелёный прогон» без единой цифры для строки запуска.
    $flags = @('--att-mb', '--vram-reserve-mib', 'STRATA_Q36_SUPER_CHUNK', '--mtp')
    $labelOf = @{ accept = 'принято'; reject = 'отклонено'; noise = 'в шуме'; 'no-data' = 'не снято' }
    $ruleVals = @([int]$rec.rule.att_mb, [int]$rec.rule.reserve_mib, [int]$rec.rule.super_chunk, [int]$rec.rule.mtp)
    $p = Get-VariantsPlan $rows $ruleVals
    if (-not $p.ok) { Say "[находка] $($p.why)"; return 1 }
    $spTxt = $(if ($null -ne $p.base_pp_spread_pct) { "$($p.base_pp_spread_pct) %" } else { 'нет повторов' })
    Say ("базис w{0}: {1} -> pp={2} (разброс {3}) tg={4}; порог = max(3 %, разброс базиса) = {5} %" -f `
         $window, $p.base_tuple, $p.base_pp, $spTxt, $p.base_tg, $p.threshold_pct)
    foreach ($v in $p.verdicts) {
        # Значения печатаются через пробел, а не «флаг=значение»: человек копирует эту строку
        # в свою команду запуска, а движок разбор «=» не обещал.
        $ppTxt = $(if ($v.pp_tok_s) { $v.pp_tok_s } else { 'нет' })
        $dpTxt = $(if ($null -ne $v.pp_delta_pct) { "$($v.pp_delta_pct) %" } else { '-' })
        $tgTxt = $(if ($v.tg_tok_s) { $v.tg_tok_s } else { 'нет' })
        $dtTxt = $(if ($null -ne $v.tg_delta_pct) { "$($v.tg_delta_pct) %" } else { '-' })
        Say ("  {0} {1}: pp={2} ({3}) tg={4} ({5}) -> {6} (базис {7})" -f `
             $flags[$v.knob_index], $v.value, $ppTxt, $dpTxt, $tgTxt, $dtTxt,
             $labelOf[$v.decision], $v.base_value)
    }
    foreach ($s in $p.skipped) { Note "нога $s отличается от базиса не одной ручкой - это не пара, в вердикт не берётся" }
    ConvertTo-Json -Depth 5 -InputObject @($p.verdicts) |
        Set-Content -LiteralPath (Join-Path $OutDir 'variants-verdict.json') -Encoding UTF8
    # Тот же носитель, что пишет Write-CeilingVerdict: -Bundle берёт OutDir целиком, поэтому
    # строка здесь = вердикт, доезжающий до нас вместе с JSONL, а не только в консоли.
    Add-Content -LiteralPath (Join-Path $OutDir 'verdict.txt') -Encoding UTF8 -Value `
        ("variants: window=$window base=$($p.base_tuple) best=$($p.best_vals -join '|') threshold_pct=$($p.threshold_pct)")
    Say ("итог: на потолке w{0} ставить --att-mb {1} --vram-reserve-mib {2} --mtp {3} и в среде STRATA_Q36_SUPER_CHUNK={4} (правило комплекта: {5})" -f `
         $window, $p.best_vals[0], $p.best_vals[1], $p.best_vals[3], $p.best_vals[2], $p.base_tuple)
    if (-not ($p.verdicts | Where-Object { $_.decision -in 'accept', 'reject' })) {
        Say '[находка] ни одна ручка не вышла за порог и ни одна не провалилась - вывод о флагах сделать нельзя'
        return 1
    }
    return 0
}

function Mode-LlamaLeg {
    $paths = Resolve-Kit
    if (-not $paths) { return 2 }
    if (-not (Test-Path -LiteralPath $paths.exeLlama)) { Fail "нет bin\llama-server.exe"; return 2 }
    $hw = Get-HardwareFile $paths
    if (-not $hw) { return 2 }
    $script:RecEngine = 'llama'
    # Лесенка та же, что у Страты (по умолчанию 128к-160к-192к-229к): правила у движков
    # разные - LLAMA_RULES кончается 163840, - поэтому ступени 196608 и 229376 снимаются с
    # предсказанием, экстраполированным с верхней ступени llama, и с той же меткой в basis.
    # Прежде нога отсекала их молча и теряла половину интересующей машину области (pre-flight
    # на 16 ГиБ с -Windows 131072,163840,229376 лишал llama-ось ступени целиком).
    $ladder = Get-RunLadder $paths 'llama'
    if (-not $ladder) { return 2 }
    if (-not @($ladder).Count) { Fail "ноге llama нечего мерить: лесенка пуста"; return 2 }
    $rows = @()
    $top = 0
    foreach ($w in ($ladder | Sort-Object)) {
        $rec = Get-Recommend $paths $hw ([int]$w) $Gguf
        if (-not $rec) { return 2 }
        if ($rec.engine -ne 'llama') { Note "на окне $w комплект предлагает не llama: нога всё равно снимается" }
        $ov = @{ ncmoe = $rec.rule.ncmoe; ub = $rec.rule.ub; b = $rec.rule.b; kv = $KvType }
        $r = Invoke-LlamaLeg $paths $rec 'ceiling' ([int]$w) $ov 1
        if (-not $r) { return 2 }
        $rows += $r
        Say ("  llama w{0,-7} rc={1} reason={2,-11} pp={3,-8} tg={4} ncmoe={5} ub={6}" -f `
             $w, $r.rc, $r.reason, $r.pp_tok_s, $r.tg_tok_s, $ov.ncmoe, $ov.ub)
        if ($r.rc -ne 0) { break }
        $top = [int]$w
    }
    # Носитель один в обоих исходах: «rows» обёрткой, а не голым списком. Без обёртки
    # ConvertTo-Json печатает одну строку как объект (проверено на pwsh 7), и читатель
    # бандла терял бы llama-ось молча - «строк=0» при файле в 874 байта.
    function Write-LlamaFile([int]$topWindow, $rows) {
        [pscustomobject]@{ engine = 'llama'; top_window = $topWindow; kv_type = $KvType
                           rows = @($rows)
                           note = 'pp/tg взяты из timings ответа /completion; сервер поднимался на каждую ногу' } |
            ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutDir 'llama-top.json') -Encoding UTF8
    }
    if ($top -eq 0) { Fail 'llama-нога: ни одна ступень не прошла'; Write-LlamaFile 0 $rows; Write-JsonIndex; return 1 }
    $rec = Get-Recommend $paths $hw $top $Gguf
    $ruleN = [int]$rec.rule.ncmoe
    foreach ($pair in @(
        @{ label = 'base'; o = @{ ncmoe = $ruleN; ub = [int]$rec.rule.ub; b = [int]$rec.rule.b; kv = $KvType } },
        @{ label = 'ncmoe+4'; o = @{ ncmoe = ($ruleN + 4); ub = [int]$rec.rule.ub; b = [int]$rec.rule.b; kv = $KvType } },
        @{ label = 'ncmoe-4'; o = @{ ncmoe = [Math]::Max(0, ($ruleN - 4)); ub = [int]$rec.rule.ub; b = [int]$rec.rule.b; kv = $KvType } },
        @{ label = 'ub-low'; o = @{ ncmoe = $ruleN; ub = 2048; b = [int]$rec.rule.b; kv = $KvType } },
        @{ label = 'kv-q8'; o = @{ ncmoe = $ruleN; ub = [int]$rec.rule.ub; b = [int]$rec.rule.b; kv = 'q8_0' } }
    )) {
        $r = Invoke-LlamaLeg $paths $rec $pair.label $top $pair.o 1
        if ($r) { $rows += $r; Say ("  llama {0,-9} w{1}: pp={2} tg={3} rc={4} {5}" -f $pair.label, $top, $r.pp_tok_s, $r.tg_tok_s, $r.rc, $r.reason) }
    }
    Write-LlamaFile $top $rows
    Write-JsonIndex
    return $(if ($rows | Where-Object { $_.rc -ne 0 }) { 1 } else { 0 })
}

function Mode-Bundle {
    $paths = Resolve-Kit -NeedGguf $false
    if (-not $paths) { return 2 }
    $hits = @(Test-NoStandPaths $OutDir)
    if ($hits.Count -and -not $AllowStandPaths) {
        foreach ($h in $hits) { Say "  путь стенда в бандле: $h" }
        Fail "гейт путей: $($hits.Count) находок - бандл не отдаётся"
        return 1
    }
    $ggufId = $null
    # Зелёный вердикт не имеет права опираться на бандл, где не прошла ни одна ступень:
    # отказ - это находка, а не «нормально снято» (проверка 3.4: саботаж ноги).
    $ceilPath = Join-Path $OutDir 'ceiling.jsonl'
    if (Test-Path -LiteralPath $ceilPath) {
        $rows = @(Get-Content -LiteralPath $ceilPath | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
        if (-not $rows.Count) { Fail 'ceiling.jsonl пуст: подъём по лесенке не состоялся'; return 2 }
        $okRows = @($rows | Where-Object { [int]$_.rc -eq 0 })
        if (-not $okRows.Count) {
            Fail "в ceiling.jsonl $($rows.Count) ступеней и ни одной прошедшей (причины: $(($rows | ForEach-Object { $_.reason }) -join ', '))"
            return 1
        }
    }
    if ($Gguf -and (Test-Path -LiteralPath $Gguf)) { $ggufId = Get-GgufIdentity $Gguf }
    # Ноги проверяются отдельно от потолка: саботаж ручки роняет только ноги, а потолок остаётся
    # зелёным - без этого гейта -Bundle выдал бы «снято» на бандле, где ни одна нога не прошла.
    foreach ($h in @(Test-LegFiles $OutDir)) { Fail "ноги: $h" }
    # Отсутствие обязательного файла бандла должно быть записано предупреждением, а не
    # молчаливым NOT MEASURED: без этих двух сверку модели с нашей не сделать.
    foreach ($core in 'model.json', 'recommend.json') {
        if (-not (Test-Path -LiteralPath (Join-Path $OutDir $core))) {
            Note "в бандле нет $core - сверка геометрии модели и предсказания комплекта невозможна"
        }
    }
    $elf = $null
    $elfPath = Join-Path $paths.root 'elf-proof.json'
    if (Test-Path -LiteralPath $elfPath) { try { $elf = Get-Content -LiteralPath $elfPath -Raw | ConvertFrom-Json } catch { Note "elf-proof.json не читается: $($_.Exception.Message)" } }
    $files = @()
    foreach ($f in (Get-ChildItem -LiteralPath $OutDir -Recurse -File)) {
        if ($f.Name -eq 'MANIFEST.json') { continue }
        $rel = $f.FullName.Substring($OutDir.Length + 1) -replace '\\', '/'
        $h = Get-FileSha256 $f.FullName
        $e = [ordered]@{ path = $rel; bytes = $f.Length; sha256 = $h }
        if (-not $h) {
            # Файл занят тем, кто его пишет: его содержимое на момент упаковки не
            # зафиксировано, поэтому подпись ставится как «не снята», а бандл уезжает
            # с находкой (rc=1) - молчать об этом зонд не вправе.
            $e.hash_error = 'файл занят процессом: хэш не снят, носитель мог дописываться во время упаковки'
            Fail "подпись: $rel - хэш не снят (файл занят процессом), его содержимое не зафиксировано"
        }
        $files += [pscustomobject]$e
    }
    $idx = $null
    $idxPath = Join-Path $OutDir 'index.json'
    if (Test-Path -LiteralPath $idxPath) { $idx = Get-Content -LiteralPath $idxPath -Raw | ConvertFrom-Json }
    # Тот же список, что и у неснятых хэшей: файл, который не открылся даже устойчивым
    # чтением, в архив лечь не может, и пусть это будет записано в подписи ДО упаковки -
    # иначе получатель увидит отсутствующий файл и решит, что архив правили после зонда.
    $unreadable = @($files | Where-Object { -not $_.sha256 } | ForEach-Object { $_.path })
    if ($hits.Count) {
        Note "гейт путей пропущен (-AllowStandPaths): $($hits.Count) отпечатков своего стенда записаны в MANIFEST"
        foreach ($h in $hits) { Say "  путь стенда в бандле: $h" }
    }
    # Мягкие метки - чужие временные пути (D:\models, C:\tmp): на чужой машине это норма,
    # поэтому они только записываются предупреждением и бандл не блокируют.
    $soft = @(Test-NoStandPaths $OutDir -Marks $SOFT_TMP_MARKS)
    foreach ($h in $soft) { Note "чужой временный путь в бандле (не дефект): $h" }
    $pi = Get-ProbeIdentity
    $manifest = [ordered]@{
        schema = 'kit-probe/1'
        taken_utc = [datetime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        # Код входит в бандл: получатель без запуска зонда должен видеть, что вердикт
        # не «снято», а «находки» или «проверка не состоялась».
        rc = $(if (@($script:ModeRc.Values) -contains 2) { 2 }
               elseif (@($script:FailReasons).Count) { 1 } else { 0 })
        mode_rc = $script:ModeRc
        host = $env:COMPUTERNAME
        os = (Get-CimInstance Win32_OperatingSystem).Caption
        powershell = $PSVersionTable.PSVersion.ToString()
        probe = 'kit572_foreign_ceiling_probe_2026-11-14.ps1'
        probe_bytes = $pi.bytes
        probe_sha256_16 = $pi.sha16
        kit_root_is_relative = 'bin/kit/run'
        archs = $(if ($elf) { $elf.archs } else { $null })
        engine_exe = @{ strata = (Get-Item -LiteralPath $paths.exeStrata).Length; llama = $(if (Test-Path -LiteralPath $paths.exeLlama) { (Get-Item -LiteralPath $paths.exeLlama).Length } else { $null }) }
        model = $ggufId
        params = @{ engine = $Engine; kv_type = $KvType; bench_pp = $BenchPp; bench_tg = $BenchTg
                    passes = $Passes; windows = $(if ($Windows.Count) { $Windows } else { 'ladder' }) }
        index = $idx
        zip_skipped = $unreadable
        fail_reasons = @($script:FailReasons)
        stand_path_hits = @($hits)
        soft_tmp_marks = @($soft)
        warnings = @($script:Warns)
        files = $files
        files_count = $files.Count
    }
    if ($files.Count -le 1) { Fail 'бандл пуст: ни одной меры не снято, отдавать нечего'; return 2 }
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutDir 'MANIFEST.json') -Encoding UTF8
    $zip = Join-Path (Split-Path $OutDir -Parent) ('kit-probe-' + (Get-Date).ToString('yyyy-MM-dd') + '-' + $env:COMPUTERNAME + '.zip')
    # Не Compress-Archive: он открывает каждый файл на FileShare.Read и на логе живого
    # движка падал исключение - код MANIFEST был уже записан, а архив не состоялся, то есть
    # дорогой прогон на чужой машине терялся целиком из-за одного файла.
    $dropped = @(New-TolerantZip -dir $OutDir -zipPath $zip -skip $unreadable)
    foreach ($d in $dropped) { Fail "упаковка: $d не открылся даже устойчивым чтением - в архив не лёг" }
    if ($unreadable.Count) { Note "в архив не легло (хэш не снят, файл занят): $($unreadable -join ', ')" }
    if (-not (Test-Path -LiteralPath $zip)) { Fail 'упаковка: архив не создан'; return 1 }
    Say "бандл: $zip ($((Get-Item -LiteralPath $zip).Length) байт, файлов: $($files.Count))"
    Say 'MANIFEST.json: файлы с sha256, чего не снималось - NOT MEASURED.'
    # Ни один записанный Fail не имеет права остаться без кода 1: MANIFEST уже написан
    # (findings в нём есть), но отдавать такой бандл как «снято» нельзя.
    if (@($script:FailReasons).Count) {
        Say "вердикт: находок $($script:FailReasons.Count) - бандл не зелёный"
        return 1
    }
    return 0
}

# --------------------------------------------------------------------------- вход

function Get-ModeList {
    <# Порядок режимов фиксированный, а не в том виде, в котором их набрал человек:
       -Variants до -Ceiling читал бы отсутствующий ceiling.jsonl и отдавал бы rc=2 там,
       где мера просто ещё не снята. -All - одна команда для чужой машины: потолок, ноги
       на нём, llama (если её просили), морда, бандл. #>
    param([string[]]$Want, [string]$Engine, [switch]$All)
    $want = @($Want)
    if ($All) {
        $want += 'ceiling', 'variants', 'smoke', 'bundle'
        # -Engine strata = «llama-нога не нужна»: снимать её всё равно что платить цену
        # подъёма по лесенке за ось, которую никто не просил.
        if ($Engine -in @('llama', 'both')) { $want += 'llama' }
    }
    return @('plan', 'ceiling', 'variants', 'llama', 'smoke', 'bundle' |
             Where-Object { $want -contains $_ } | Select-Object -Unique)
}

function Get-WorstRc($Codes) {
    # 2 («проверка не состоялась») старше 1 («находка») и того старше 0: иначе бандл, где
    # половина мер не снялась, выглядел бы просто «есть находки».
    $c = @(foreach ($x in $Codes) { if ($null -ne $x) { [int]$x } })
    if (-not $c.Count) { return 2 }
    if ($c -contains 2) { return 2 }
    if ($c -contains 1) { return 1 }
    return 0
}

function Get-ModeRc($Value) {
    <# Режим обязан вернуть РОВНО ОДИН код возврата. Прежний код складывал в $script:ModeRc
       всё, что режим отдал, и `[int]` в редукторе на массиве бросал исключение посреди цепочки:
       отказ одного режима обрывал следующие за ним, включая -Bundle, то есть человек на чужой
       машине оставался без архива с уже снятыми цифрами. Здесь та же оплошность стоит только
       rc=2 с именованной причиной, а остальные режимы дособираются. #>
    $a = @($Value | Where-Object { $null -ne $_ })
    if ($a.Count -ne 1) {
        Fail "режим вернул $($a.Count) значения вместо одного кода возврата: «$(($a -join ','))»"
        return 2
    }
    $n = 0
    if (-not [int]::TryParse("$($a[0])", [ref] $n)) {
        Fail "код режима «$($a[0])» не число, бывает 0 (снято), 1 (находка), 2 (не состоялось)"
        return 2
    }
    if ($n -notin @(0, 1, 2)) {
        Fail "код режима = $n, бывает 0 (снято), 1 (находка), 2 (не состоялось)"
        return 2
    }
    return $n
}

if ($SelfTest) { exit (Mode-SelfTest) }
if (-not $KitDir) { Fail 'нет -KitDir'; exit 2 }
if ($Engine -notin @('strata', 'llama', 'both')) { Fail "для -Engine получено «$Engine», бывает strata | llama | both"; exit 2 }
$want = @()
if ($Plan) { $want += 'plan' }
if ($Ceiling) { $want += 'ceiling' }
if ($Variants) { $want += 'variants' }
if ($Llama) { $want += 'llama' }
if ($Smoke) { $want += 'smoke' }
if ($Bundle) { $want += 'bundle' }
$modes = @(Get-ModeList -Want $want -Engine $Engine -All:$All)
if (-not $modes.Count) {
    Fail 'не выбран режим: -SelfTest, -Plan, -Ceiling, -Variants, -Llama, -Smoke, -Bundle или -All'
    exit 2
}
Say ("режимы: {0}" -f ($modes -join ' -> '))

$rc = 0
foreach ($m in $modes) {
    switch ($m) {
        'plan' { $r = Mode-Plan }
        'ceiling' { $r = Mode-Ceiling }
        'variants' { $r = Mode-Variants }
        'llama' { $r = Mode-LlamaLeg }
        'smoke' {
            $paths = Resolve-Kit
            if (-not $paths) { $r = 2 }
            else {
                $hw = Get-HardwareFile $paths
                if (-not $hw) { $r = 2 }
                else {
                    $script:RecEngine = 'strata'
                    $rec = Get-Recommend $paths $hw 0 $Gguf
                    if (-not $rec) { $r = 2 }
                    else { $script:smokeWindow = [int]$rec.window; $s = Invoke-Smoke $paths $hw; $r = $(if ($s -and $s.rc -eq 0) { 0 } else { 1 }) }
                }
            }
        }
        'bundle' { $r = Mode-Bundle }
    }
    $r = Get-ModeRc $r
    $script:ModeRc[$m] = $r
    # Отказ одного режима НЕ обрывает цепочку. В опубликованном архиве нет kit\serve и
    # kit\strata_cli, поэтому -Smoke закономерно отдаёт 2; прежний exit 2 здесь убивал и
    # -Bundle, то есть человек на чужой машине оставался без MANIFEST.zip ровно там, где
    # всё остальное было снято.
    if ($r -eq 2) { Say "режим «$m» — ПРОВЕРКА НЕ СОСТОЯЛСЯ, остальные режимы продолжаются" }
    $rc = Get-WorstRc @($script:ModeRc.Values)
}
Say ("итог по режимам: " + (($modes | ForEach-Object { "$_=$(if ($script:ModeRc[$_] -eq 2) { 'не состоялось' } elseif ($script:ModeRc[$_] -eq 1) { 'находка' } else { 'снято' })" }) -join '; '))
Say "код возврата: $rc (0 - снято, 1 - находка, 2 - мера не состоялась)"
exit $rc
