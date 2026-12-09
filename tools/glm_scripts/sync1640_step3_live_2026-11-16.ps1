#Requires -Version 7.0
<#
.SYNOPSIS
    Шаг 3 плана 16.11 (второй цикл): живость обоих движков на heretic Q4_K_M с D:.

.DESCRIPTION
    Носители - штатные, ничего не изобретает:
      - генерация Страты (гейт 4k и смоук 96k) - harness/scripts/live_strata.py прогонным профилем
        (скрипт сам пишет E:\tmp\strata-<port>.json, различает «ещё грузится» и детерминированный
        отказ, снимает pp/tg строкой движка). Профили - копия эталонных harness/config/
        strata-heretic-q4km-smoke.json и -96k.json с подменой exe/cwd/lib_dirs/log на сборку
        sync1636-build-strata;
      - /props 200 + n_ctx (критерий плана, которого у live_strata нет) - own-блок: тот же штатный
        запуск `python -m serve.server --engine strata --config ... --port ...`, минимальная генерация
        для снятия lazy_load, чтение /props, живость по процессу движка (12.11: движок мог упасть
        при живом serve.server);
      - llama-нога - аргументы Test-Server из kit502 дословно (-ngl 0, ctx 512), но мерится build-дерево,
        не stage, и добавлен короткий completion (требование плана).
    Снятие процесса - taskkill /T /F по дереву (15.11: Stop-Process снимает только прямое дитя,
    осиротевший движок держит порт и VRAM) + TCP-проба порта после убийства.

    Коды: 0 - все проверки зелёные; 1 - хотя бы одна упала; 2 - проверка не состоялась (нет сборки,
    входов или карта/память заняты).
#>
[CmdletBinding()]
param(
    [switch]$PreflightOnly,
    # Only - выбор блоков (по умолчанию A,B,C,D). Правка 16.11: блок A падал мгновенно, потому что
    # запрос уходил до bind порта (в блоке D такой опрос есть); починенный A перезапускается один,
    # не пережигая 40 минут на B и C.
    [string[]]$Only = @('A', 'B', 'C', 'D'),
    # LogTag - суффикс имён журналов (правка 16.11): перезапуск отдельного блока не должен затирать
    # основной Store-лог, иначе приёмка d4_live теряет срез B-D боевого прогона.
    [string]$LogTag = '',
    # ModelPath/ModelBytes/TokPath - правка 16.11 (22:0x): Q4_K_M уехала с D: в ходе передислокации
    # моделей, на D: теперь Q5_K_M (24 764 032 832 Б), а прежняя константа ломала префлайт. Путь
    # вынесен параметром, чтобы носитель не переписывать под каждый носитель модели; дефолт -
    # плановый D:, размер сверяется с фактом и при mismatch префлайт отказывает.
    [string]$ModelPath = '',
    [long]$ModelBytesPlan = 0,
    [string]$TokPath = '',
    # ProfilesOnly - только сборка прогонных профилей (мутация exe/lib_dirs/cwd/args/env), без запуска
    # чего бы то ни было: правка 16.11, потому что эталон 96k несёт cwd и exe чужого дерева, и без
    # этого режима дефект виден только в боевом GPU-прогоне. Сборочные бинарники в этом режиме
    # не требуются.
    [switch]$ProfilesOnly
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$StrataBuild = 'F:\tmp\sync1636-build-strata'
$LlamaBin    = 'F:\tmp\sync1636-build-llama\bin'
$Model       = if ($ModelPath) { $ModelPath } else { 'D:\Strata\models\llmfan46\Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf' }
$ModelBytes  = if ($ModelBytesPlan -gt 0) { $ModelBytesPlan } else { 21233608512 }
$Tok         = if ($TokPath) { $TokPath } else { 'D:\Strata\packs\qwen36-heretic\tokenizer' }
$Root        = 'C:\Projects\Strata-3060Ti'
$Live        = Join-Path $Root 'harness\scripts\live_strata.py'
$VenvPy      = Join-Path $Root 'engine\.venv\Scripts\python.exe'
$Work        = 'E:\tmp\sync1640'
$Store       = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$PortProps   = 8841; $Port4k = 8842; $Port96k = 8843; $PortLlama = 8844

$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    Set-Content -LiteralPath (Join-Path $Work ("sync1636-live{0}.log" -f $LogTag)) -Value $txt -Encoding UTF8
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try { Set-Content -LiteralPath (Join-Path $Store ("sync1636-live{0}-2026-11-16.log" -f $LogTag)) -Value $txt -Encoding UTF8 -ErrorAction Stop }
        catch { Write-Host "  копия в хранилище НЕ записана: $($_.Exception.Message)" }
    }
}
function Stop-Tree([int]$procId) {
    & taskkill.exe /T /F /PID $procId 2>&1 | Out-Null
    Start-Sleep -Seconds 2
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $script:lastPort); $open = $true } catch { $open = $false } finally { $c.Close() }
    Say ("  порт {0} после снятия: {1}" -f $script:lastPort, $(if ($open) { 'ЗАНЯТ (дерево не снято!)' } else { 'свободен' }))
    return (-not $open)
}
function Invoke-Json([string]$url, [hashtable]$body, [int]$timeoutSec) {
    $json = $body | ConvertTo-Json -Depth 6
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    return Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $bytes -TimeoutSec $timeoutSec
}
function Run-Step([string]$what, [string]$exe, [string[]]$argv, [string]$logFile) {
    # дословно носитель kit502: rc снимается с процесса, вывод - с файла, не из пайпа
    Say ''
    Say ("=== {0} ===" -f $what)
    Say ("  {0} {1}" -f $exe, ($argv -join ' '))
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 30
        Say ("  ... {0} мин" -f [int]$sw.Elapsed.TotalMinutes)
        if ($sw.Elapsed.TotalMinutes -gt 60) { try { $p.Kill() } catch { }; Say '  ОТКАЗ: шаг не завершился за 60 мин'; break }
    }
    $p.WaitForExit()
    $txt = $oT.Result + "`r`n--- stderr ---`r`n" + $eT.Result
    Set-Content -LiteralPath $logFile -Value $txt -Encoding UTF8
    $lines = @($txt -split "`r?`n" | Where-Object { $_ -ne '' })
    Say ("  rc={0}, время={1} мин, лог={2} ({3} Б)" -f $p.ExitCode, [int]$sw.Elapsed.TotalMinutes, $logFile, (Get-Item -LiteralPath $logFile).Length)
    foreach ($l in @($lines | Select-Object -Last 12)) { Say ("    | {0}" -f $l.Trim()) }
    return $p.ExitCode
}

Say '=== шаг 3 (живость, второй цикл): предполёт ==='
$fail = 0
# Носитель модели печатается явно: 16.11 Q4_K_M уехала с SSD на HDD (G:), и прогон на HDD
# надо видеть в журнале, а не выводить постфактум из таймаута загрузки (09.11).
Say ("  модель: {0}" -f $Model)
foreach ($p in @($Model, $Tok, $Live, $VenvPy, (Join-Path $Root 'harness\scripts\gate_ram.ps1'), (Join-Path $Root 'engine\serve\server.py'))) {
    if (-not (Test-Path -LiteralPath $p)) { Say "  ОТКАЗ: нет входа $p"; $fail++ }
}
if ((Test-Path -LiteralPath $Model) -and (Get-Item -LiteralPath $Model).Length -ne $ModelBytes) {
    Say ("  ОТКАЗ: размер модели {0} != плановый {1}" -f (Get-Item -LiteralPath $Model).Length, $ModelBytes); $fail++
}
if ($ProfilesOnly) {
    Say '  режим ProfilesOnly: бинарники сборки не требую, меряю только сборку профилей'
} else {
    foreach ($b in @('strata-q36.exe', 'strata.exe', 'strata_kq.dll')) {
        $p = Join-Path $StrataBuild $b
        if (-not (Test-Path -LiteralPath $p)) { Say "  ОТКАЗ: шаг 2 не дал $p"; $fail++ } else { Say ("  вход: {0} {1} Б" -f $b, (Get-Item -LiteralPath $p).Length) }
    }
    $ls = Join-Path $LlamaBin 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $ls)) { Say "  ОТКАЗ: нет $ls (сборка llama)"; $fail++ }
    else { Say ("  вход: llama-server.exe {0} Б" -f (Get-Item -LiteralPath $ls).Length) }
    # Замер 16.11 на дереве sync1622: build_kit и в build-дереве оставляет в llama-server.exe
    # загрузчик (10 752 Б), вся нога - в llama-server-impl.dll. Гейт по размеру exe давал ложный
    # отказ; меряем наличием и размером impl-dll.
    $impl = Join-Path $LlamaBin 'llama-server-impl.dll'
    if (-not (Test-Path -LiteralPath $impl)) { Say "  ОТКАЗ: нет $impl - загрузчик без ноги не запустится"; $fail++ }
    else {
        $imps = (Get-Item -LiteralPath $impl).Length
        Say ("  вход: llama-server-impl.dll {0} Б" -f $imps)
        if ($imps -lt 1048576) { Say '  ОТКАЗ: llama-server-impl.dll меньше 1 МиБ - нога не собрана'; $fail++ }
    }
}
# live_strata берёт из master.txt ПЕРВЫЕ chars символов (python-символы, не байты): блок C просит
# 60 000, значит файл должен тянуть минимум столько - замер 16.11 дал 444 169 символов.
$mtext = $null
foreach ($mp in @((Join-Path $Work 'master.txt'), 'E:\tmp\master.txt')) {
    if (Test-Path -LiteralPath $mp) { $mtext = $mp; break }
}
if (-not $mtext) { Say '  ОТКАЗ: нет E:\tmp\master.txt (вход live_strata для chars)'; $fail++ }
else {
    $mchars = ([IO.File]::ReadAllText($mtext, [Text.Encoding]::UTF8)).Length
    Say ("  вход: master.txt {0} символов из {1}" -f $mchars, $mtext)
    if ($mchars -lt 60000) { Say "  ОТКАЗ: master.txt короче 60 000 символов - блок C (96k) не наберёт промпт"; $fail++ }
}
$freeRam = [int](Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1048576
Say ("  свободно RAM {0:N1} ГиБ (llama-нога -ngl 0 берёт ~21 ГиБ модели в RAM)" -f $freeRam)
if ($freeRam -lt 24 -and -not $ProfilesOnly) {
    Say '  ОТКАЗ: RAM меньше 24 ГиБ - llama-нога на CPU не влезет, проверка не состоится'; $fail++
}
if ($fail -ne 0) { Say "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: замечаний $fail"; Save-Log; exit 2 }
Say 'предполёт зелёный'
if ($PreflightOnly) { Save-Log; exit 0 }

New-Item -ItemType Directory -Force -Path $Work | Out-Null
# прогонные профили: копия эталонов harness/config c подменой путей на сборку второго цикла
function New-Profile([string]$src, [string]$dst, [string]$logName, [int]$port) {
    $cfg = Get-Content -LiteralPath $src -Raw | ConvertFrom-Json
    $cfg.exe = (Join-Path $StrataBuild 'strata-q36.exe')
    $cfg.log = (Join-Path $Root ("harness\logs\" + $logName))
    $cfg.lib_dirs = @($StrataBuild, 'F:\CUDA\cuda-13.3\bin')
    # cwd эталонных профилей смотрит в чужие деревья (smoke - engine\build, 96k - вообще копию на E:),
    # а serve.server разрешает им относительные пути и поднимает движок именно из cwd. Пишем рабочее
    # дерево второго цикла, иначе «живность» снималась бы с чужой сборки.
    $cfg.cwd = (Join-Path $Root 'engine')
    $cfg.port = $port
    # Дефект 16.11 (22:1x): профиль подменял exe/lib_dirs/cwd, но НЕ путь модели в args - после
    # передислокации heretic Q4_K_M с D: на G: движок звал несуществующий файл и умирал ДО READY.
    # Из-за этого блок A давал 503 «the engine did not start (try 1..3)», и по ложному симптому
    # можно было записать HDD в виновники (ср. 09.11 «server did not start» на 128k). Переписываю
    # --native и `tokenizer` на фактические входы прогона; отсутствие пары - отказ, а не тихий пропуск.
    $ni = [Array]::IndexOf($cfg.args, '--native')
    if ($ni -lt 0 -or $ni + 1 -ge $cfg.args.Count) {
        Say "  ОТКАЗ: в профиле $dst нет пары --native <путь> - путь модели подменить некуда"
        Save-Log; exit 2
    }
    $oldNative = $cfg.args[$ni + 1]
    $cfg.args[$ni + 1] = $Model
    $oldTok = [string]$cfg.tokenizer
    $cfg.tokenizer = $Tok
    Say ("  профиль {0}: native {1} -> {2}; tokenizer {3} -> {4}" -f (Split-Path $dst -Leaf), $oldNative, $Model, $oldTok, $Tok)
    $cfg | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $dst -Encoding UTF8
    Say ("  профиль: {0} (exe={1}, cwd={2}, порт {3})" -f $dst, $cfg.exe, $cfg.cwd, $port)
}
$p4 = Join-Path $Work 'live-heretic-4k.json'; $p96 = Join-Path $Work 'live-heretic-96k.json'
New-Profile (Join-Path $Root 'harness\config\strata-heretic-q4km-smoke.json') $p4 'live1640-heretic-4k.log' $Port4k
New-Profile (Join-Path $Root 'harness\config\strata-heretic-q4km-96k.json')  $p96 'live1640-heretic-96k.log' $Port96k
# эталон 96k - значения из поля `src` правила (harness/config/strata-coder-96k.json): super_chunk 8
# (принят coder-сеткой 11.11, память strata-kit-super-chunk) и reserve 512; heretic-профиль старше
# перевода и несёт 4/768
$cfg96 = Get-Content -LiteralPath $p96 -Raw | ConvertFrom-Json
# Страховка 16.11: IndexOf несуществующего флага даёт -1, и запись в [(-1)+1] молча Заменила бы
# args[0] - промпт-флаг --native. Поэтому только по найденному индексу, иначе - отказ.
$ri = [Array]::IndexOf($cfg96.args, '--vram-reserve-mib')
if ($ri -lt 0 -or $ri + 1 -ge $cfg96.args.Count) {
    Say '  ОТКАЗ: в профиле 96k нет пары --vram-reserve-mib <значение> - правку применять некуда'
    Save-Log; exit 2
}
$cfg96.args[$ri + 1] = '512'
$cfg96.env.STRATA_Q36_SUPER_CHUNK = '8'
$cfg96 | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $p96 -Encoding UTF8
Say ("  профиль 96k: super_chunk 8, reserve 512 (эталон правила), индекс флага {0}" -f $ri)

if ($ProfilesOnly) {
    Say ''
    Say '=== ProfilesOnly: содержимое прогонных профилей (движки НЕ запускал) ==='
    foreach ($pp in @($p4, $p96)) {
        $c = Get-Content -LiteralPath $pp -Raw | ConvertFrom-Json
        Say ("  {0}" -f $pp)
        Say ("    exe     : {0}" -f $c.exe)
        Say ("    cwd     : {0} (существует: {1})" -f $c.cwd, (Test-Path -LiteralPath $c.cwd))
        Say ("    порт    : {0}, модель: {1}" -f $c.port, $c.model_name)
        Say ("    lib_dirs: {0}" -f ($c.lib_dirs -join ' | '))
        Say ("    args    : {0}" -f ($c.args -join ' '))
        $envPairs = @($c.env.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" })
        Say ("    env     : {0}" -f $(if ($envPairs.Count) { $envPairs -join ' ' } else { '<ключа env в профиле нет>' }))
        Say ("    before_load: {0}" -f $c.before_load)
    }
    Say 'ProfilesOnly: мутация профилей проверена, боевой прогон не начат'
    Save-Log; exit 0
}

$checks = [ordered]@{}

if ($Only -contains 'A') {
Say ''
Say '=== A. Страта /props 200 + n_ctx (4k, штатный запуск serve.server) ==='
$cfg4 = Get-Content -LiteralPath $p4 -Raw | ConvertFrom-Json
$propsCfg = Join-Path $Work ("props-{0}.json" -f $PortProps)
$cfg4.port = $PortProps
$cfg4 | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $propsCfg -Encoding UTF8
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $VenvPy
foreach ($a in @('-m', 'serve.server', '--engine', 'strata', '--config', $propsCfg, '--port', "$PortProps")) { $psi.ArgumentList.Add($a) }
$psi.WorkingDirectory = Join-Path $Root 'engine'
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
$script:lastPort = $PortProps
$sv = [System.Diagnostics.Process]::Start($psi)
$oT = $sv.StandardOutput.ReadToEndAsync(); $eT = $sv.StandardError.ReadToEndAsync()
# ожидание bind (правка 16.11): прежний код стрелял completions сразу и ловил connection refused
# до, чем serve.server поднял слушателя, а finally снимал дерево - отказ был дефектом мерки, не сборки.
$alive = $false
$swA = [System.Diagnostics.Stopwatch]::StartNew()
$respA = $null
while ($swA.Elapsed.TotalSeconds -lt 600 -and -not $sv.HasExited) {
    try {
        $respA = Invoke-WebRequest -Uri "http://127.0.0.1:$PortProps/props" -UseBasicParsing -TimeoutSec 3 -SkipHttpErrorCheck
        if ($respA.StatusCode -eq 200) { $alive = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 500
}
try {
    if ($alive) {
        $nctx = ([regex]'"n_ctx"\s*:\s*(\d+)').Matches($respA.Content) | ForEach-Object { [int]$_.Groups[1].Value } | Select-Object -First 1
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$PortProps/v1/chat/completions" -Method Post -TimeoutSec 600 -ContentType 'application/json' `
            -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ model = $cfg4.model_name; messages = @(@{ role = 'user'; content = 'Скажи одно слово.' }); max_tokens = 8; temperature = 0 } | ConvertTo-Json)))
        $eng = @(Get-Process -Name 'strata-q36' -ErrorAction SilentlyContinue)
        Say ("  /props 200, n_ctx={0} (ждём 4096), движок: {1}, finish={2}" -f $nctx, $(if ($eng.Count) { "жив (PID $($eng[0].Id))" } else { 'НЕТ ПРОЦЕССА' }), $r.choices[0].finish_reason)
        $checks['A_props_4k'] = ($nctx -eq 4096 -and $eng.Count -gt 0)
    } elseif ($sv.HasExited) {
        Say "  ОТКАЗ A: serve.server завершился сам, код=$($sv.ExitCode) через $([int]$swA.Elapsed.TotalSeconds) с"
        $checks['A_props_4k'] = $false
    } else {
        Say '  ОТКАЗ A: /props не ответил 200 за 600 с (слушатель не поднялся)'
        $checks['A_props_4k'] = $false
    }
} catch {
    Say "  ОТКАЗ A: $($_.Exception.Message)"
    $checks['A_props_4k'] = $false
} finally {
    # Порядок 16.11 (дедлок первого боевого прогона): $oT.Result читается ТОЛЬКО после снятия
    # процесса - поток живого движка не закрывается, и чтение из catch вешало скрипт навечно
    # (serve.server 8841 грузил модель, мерка молчала 13+ мин).
    if (-not $sv.HasExited) { [void](Stop-Tree $sv.Id) } else { Say ("  serve.server завершился сам, код={0}" -f $sv.ExitCode) }
    $txtA = ($oT.Result + "`r`n--- stderr ---`r`n" + $eT.Result)
    Set-Content -LiteralPath (Join-Path $Work 'A-serve.out') -Value $txtA -Encoding UTF8
    if (-not $checks['A_props_4k']) {
        foreach ($l in @(($txtA -split "`r?`n" | Where-Object { $_ -ne '' }) | Select-Object -Last 8)) { Say ("    | {0}" -f $l.Trim()) }
    }
}
}

if ($Only -contains 'B') {
Say ''
Say '=== B. Страта 4k-гейт генерацией (live_strata, chars=4000) ==='
$env:PYTHONIOENCODING = 'utf-8'
$rcB = Run-Step 'live_strata 4k' $VenvPy @($Live, $p4, '2048', '4000', "$Port4k") (Join-Path $Work 'live-4k.out')
$checks['B_live4k'] = ($rcB -eq 0)
Say "  live_strata rc=$rcB"
}

if ($Only -contains 'C') {
Say ''
Say '=== C. Страта 96k-смоук (live_strata, chars=60000; грубые pp/tg, НЕ сетка) ==='
$rcC = Run-Step 'live_strata 96k' $VenvPy @($Live, $p96, '2048', '60000', "$Port96k") (Join-Path $Work 'live-96k.out')
$checks['C_live96k'] = ($rcC -eq 0)
Say "  live_strata rc=$rcC"
}

if ($Only -contains 'D') {
Say '=== D. llama-нога: Test-Server-аргументы kit502 build-деревом + короткий completion ==='
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $ls
foreach ($a in @('-m', $Model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1', '--port', "$PortLlama", '--threads', '8')) { $psi.ArgumentList.Add($a) }
$psi.WorkingDirectory = $LlamaBin
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
$script:lastPort = $PortLlama
$sv = [System.Diagnostics.Process]::Start($psi)
$oT = $sv.StandardOutput.ReadToEndAsync(); $eT = $sv.StandardError.ReadToEndAsync()
$alive = $false
$sw = [System.Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt 900 -and -not $sv.HasExited) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$PortLlama/props" -UseBasicParsing -TimeoutSec 3 -SkipHttpErrorCheck
        if ($resp.StatusCode -eq 200) { $alive = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 500
}
try {
    if ($alive) {
        $propsRaw = $resp.Content
        $nctx = ([regex]'"n_ctx"\s*:\s*(\d+)').Matches($propsRaw) | ForEach-Object { [int]$_.Groups[1].Value } | Select-Object -First 1
        $c = Invoke-Json "http://127.0.0.1:$PortLlama/completion" @{ prompt = 'Привет. Столица Франции:'; n_predict = 16 } 300
        Say ("  llama ЖИВ: /props 200, n_ctx={0}, completion {1} симв." -f $nctx, ([string]$c.content).Length)
        $checks['D_llama'] = ($nctx -eq 512 -and ([string]$c.content).Length -gt 0)
    } else {
        $code = $(if ($sv.HasExited) { $sv.ExitCode } else { 'жив, но нет /props за 900 с' })
        Say "  llama УМЕР/не дождалась: код=$code"
        $checks['D_llama'] = $false
    }
} catch {
    Say "  ОТКАЗ D: $($_.Exception.Message)"
    $checks['D_llama'] = $false
} finally {
    # тот же порядок, что в A (дедлок 16.11): потоки читаем после снятия дерева
    if (-not $sv.HasExited) { [void](Stop-Tree $sv.Id) }
    $txtD = ($eT.Result + "`r`n--- stdout ---`r`n" + $oT.Result)
    Set-Content -LiteralPath (Join-Path $Work 'D-llama.out') -Value $txtD -Encoding UTF8
    if (-not $checks['D_llama']) {
        foreach ($l in @(($txtD -split "`r?`n" | Where-Object { $_ -ne '' }) | Select-Object -Last 8)) { Say ("    | {0}" -f $l.Trim()) }
    }
}
}

Say ''
Say '=== сводка шага 3 ==='
foreach ($k in $checks.Keys) { Say ("  {0,-14} {1}" -f $k, $(if ($checks[$k]) { 'OK' } else { 'ПРОВАЛ' })) }
$bad = @($checks.Values | Where-Object { $_ -ne $true }).Count
Save-Log
if ($bad -eq 0) { Say 'шаг 3 зелёный'; exit 0 } else { Say "шаг 3: провалов $bad"; exit 1 }
