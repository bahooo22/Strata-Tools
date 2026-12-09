#Requires -Version 7.0
<#
.SYNOPSIS
    Собирает ИЗДЕЛИЕ для стендового пересъёма зонда (Шаг 3.3): копия комплекта, в которой
    llama-носители заменены бинарниками этого прогона сборки.

.DESCRIPTION
    Зачем копия, а не замена в месте:
      * dist\gpu-infer-kit - комплект, на котором работает соседний диалог и на котором снят
        прежний бандл E:\tmp\p572-b14. Перезаписывать его bin\ значит молча менять носитель
        чужих замеров.
      * зонд принимает -KitDir, поэтому изделием может быть любой каталог той же раскладки.
    Свежесть обязательна: 14.11 в bin\ лежал ggml-cuda.dll прошлого прогона, и гейт архитектуры
    доказывал sm_86/89/120 по файлу, который этот прогон не писал. Здесь тот же обман ловится
    ДО копирования: дата записи каждого носителя должна быть не раньше начала сборки.
    Файлы Страты не трогаются: прогон сборки шёл с -Engines llama, поэтому strata-q36.exe и
    strata.exe в изделии остаются ровно те, на которых известен потолок стенда.

 КОДЫ ВОЗВРАТА
    0 - изделие собрано и все llama-носители комплекта написаны этим прогоном;
    1 - находка: имя есть в bin комплекта, но сборка его не писала - в изделии этот файл
        останется старым (полный перенос только когда сборка покрыла весь набор);
    2 - проверка не состоялась: нет комплекта-источника, нет сборки, носитель старый,
        изделие уже существует, копирование не удалось.
#>
[CmdletBinding()]
param(
    [string]$BuildDir = "C:\Projects\Strata-3060Ti\llama-kit\build-kit-sync",
    [string]$SrcKit   = "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit",
    [string]$DstKit   = "C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-b15",
    [string]$BuildLog = "E:\tmp\p572-build03.log",
    [datetime]$RunStart = [datetime]::MinValue,
    [string]$Gguf = "D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf",
    [string]$OutDir = "E:\tmp\p576-b15",
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Имена Страты и подтянутые redist: их сборка этого прогона не писала, заменять нечем.
$Keep = @('strata.exe', 'strata-q36.exe', 'cublas64_13.dll', 'cublasLt64_13.dll')

function H16([string]$p) {
    (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.Substring(0, 16).ToLower()
}

function Get-Carriers([string]$build, [string]$src) {
    # Идём ОТ КОМПЛЕКТА, а не от сборки: комплект обязан получить свежий носитель по каждому
    # своему llama-имени. Если имени нет в сборке, файл в изделии остался прежним - вот это и
    # есть опасная тишина (14.11 в bin\ лежал ggml-cuda.dll прошлого прогона). Лишние файлы
    # сборки - примечание: комплект штатно несёт меньший набор, чем build\bin.
    $b = @{}
    foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $build 'bin') -File -ErrorAction SilentlyContinue)) {
        $b[$f.Name.ToLower()] = $f
    }
    $take = @(); $missing = @()
    foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $src 'bin') -File -ErrorAction SilentlyContinue)) {
        $n = $f.Name.ToLower()
        if ($Keep -contains $n) { continue }
        if ($b.ContainsKey($n)) { $take += [pscustomobject]@{ name = $f.Name; src = $b[$n] } }
        else { $missing += $f.Name }
    }
    # «лишним» называется имя, которого НЕТ в комплекте: сверять нужно с набором комплекта, а
    # не с $Keep. Прежняя фильтр-строка через $Keep объявляла лишними все общие носители - то
    # есть печатала примечание ровно про те файлы, которые мера как раз переносит (ловлено
    # 15.11 на настоящем дереве: девять имён в «лишнем» и те же девять в списке замены).
    $kn = @{}
    foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $src 'bin') -File -ErrorAction SilentlyContinue)) {
        $kn[$f.Name.ToLower()] = $true
    }
    $extra = @($b.Keys | Where-Object { -not $kn.ContainsKey($_) } |
               ForEach-Object { $b[$_].Name } | Sort-Object)
    return [pscustomobject]@{ take = @($take); missing = @($missing); extra = @($extra) }
}

if ($SelfTest) {
    # Четыре посаженных входа: старый носитель, изделие на месте, пустая сборка и зелёный
    # перенос. Каждый обязан дать ожидаемый код с именованной причиной, иначе прогон на
    # настоящем дереве может «не состояться» молча или, наоборот, прокопировать половину.
    $root = Join-Path $env:TEMP ('kit576-self-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    $fails = 0
    $pw = (Get-Process -Id $PID).Path
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    foreach ($d in @('build\bin', 'src\bin', 'src\kit', 'dst-exists')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $root $d) | Out-Null
    }
    Set-Content -LiteralPath (Join-Path $root 'src\kit\recommend.py') -Value 'x'
    Set-Content -LiteralPath (Join-Path $root 'dst-exists\already') -Value 'x'
    $ggufFake = Join-Path $root 'fake.gguf'
    Set-Content -LiteralPath $ggufFake -Value ('x' * 64)
    # три общих имени, как в настоящем бинарном наборе: меньше трёх - link-стадия не завершилась
    foreach ($n in @('ggml-cuda.dll', 'llama.dll', 'ggml-base.dll')) {
        Set-Content -LiteralPath (Join-Path $root ("src\bin\" + $n)) -Value 'old-content'
        Set-Content -LiteralPath (Join-Path $root ("build\bin\" + $n)) -Value ("fresh-" + $n)
    }
    # посадка: ggml-cuda.dll с датой до начала сборки
    (Get-Item (Join-Path $root 'build\bin\ggml-cuda.dll')).LastWriteTime = (Get-Date).AddDays(-2)
    # лишнее в сборке (комплект его не несёт) - примечание, код возврата оно не меняет
    Set-Content -LiteralPath (Join-Path $root 'build\bin\extra-tool.exe') -Value 't'
    $logFake = Join-Path $root 'build.log'
    Set-Content -LiteralPath $logFake -Value 'build rc=0'
    $rs = (Get-Date).AddHours(-1)
    $cases = @(
        [pscustomobject]@{ n = 'носитель не писан этим прогоном'; exp = 2; art = '';
            needle = 'старше начала сборки';
            a = @('-BuildDir', (Join-Path $root 'build'), '-SrcKit', (Join-Path $root 'src'),
                  '-DstKit', (Join-Path $root 'dst1'), '-RunStart', $rs.ToString('o'),
                  '-Gguf', $ggufFake) },
        [pscustomobject]@{ n = 'изделие уже существует'; exp = 2; art = '';
            needle = 'уже существует';
            a = @('-BuildDir', (Join-Path $root 'build'), '-SrcKit', (Join-Path $root 'src'),
                  '-DstKit', (Join-Path $root 'dst-exists'), '-RunStart', $rs.ToString('o'),
                  '-Gguf', $ggufFake) },
        [pscustomobject]@{ n = 'нет сборки'; exp = 2; art = '';
            needle = 'нет bin у сборки';
            a = @('-BuildDir', (Join-Path $root 'нет-такой'), '-SrcKit', (Join-Path $root 'src'),
                  '-DstKit', (Join-Path $root 'dst2'), '-RunStart', $rs.ToString('o'),
                  '-Gguf', $ggufFake) },
        [pscustomobject]@{ n = 'зелёный перенос (все носители свежие)'; exp = 0;
            art = (Join-Path $root 'dst3\bin\llama.dll'); needle = '';
            a = @('-BuildDir', (Join-Path $root 'build-ok'), '-SrcKit', (Join-Path $root 'src'),
                  '-DstKit', (Join-Path $root 'dst3'), '-RunStart', $rs.ToString('o'),
                  '-Gguf', $ggufFake) },
        [pscustomobject]@{ n = 'носитель комплекта не собран'; exp = 1;
            art = (Join-Path $root 'dst4\bin\llama.dll'); needle = 'llama-server-impl.dll';
            a = @('-BuildDir', (Join-Path $root 'build-ok'), '-SrcKit', (Join-Path $root 'src5'),
                  '-DstKit', (Join-Path $root 'dst4'), '-RunStart', $rs.ToString('o'),
                  '-Gguf', $ggufFake) }
    )
    # для зелёного входа - копия сборки без посаженной старой даты: Copy-Item сохраняет mtime,
    # поэтому свежие метки ставятся явно, иначе зелёный контроль проверил бы посадку.
    Copy-Item -LiteralPath (Join-Path $root 'build') -Destination (Join-Path $root 'build-ok') -Recurse -Force
    Get-ChildItem -LiteralPath (Join-Path $root 'build-ok\bin') -File | ForEach-Object {
        $_.LastWriteTime = Get-Date
    }
    # посадка пятого входа: имя есть в комплекте, но сборки его не писали
    Copy-Item -LiteralPath (Join-Path $root 'src') -Destination (Join-Path $root 'src5') -Recurse -Force
    Set-Content -LiteralPath (Join-Path $root 'src5\bin\llama-server-impl.dll') -Value 'старое'
    foreach ($c in $cases) {
        $o = & $pw -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath @($c.a) 2>&1 | Out-String
        $rc = $LASTEXITCODE
        $ok = ($rc -eq $c.exp)
        # примета в выводе обязательна: код, полученный не по той причине, контролем не считается
        if ($c.needle) { $ok = $ok -and ($o -like ('*' + $c.needle + '*')) }
        if ($c.art) { $ok = $ok -and (Test-Path -LiteralPath $c.art) }
        if ($c.exp -eq 0) {
            # Set-Content дописывает перевод строки, поэтому сравнивается Trim, а не_raw:
            # иначе зелёный контроль падал бы на оформлении, а не на содержимом переноса.
            $got = (Get-Content -LiteralPath (Join-Path $root 'dst3\bin\llama.dll') -Raw).Trim()
            $ok = $ok -and ($got -eq 'fresh-llama.dll')
            # примета пары «было/стало»: если хэши в таблице совпадают, мера ничего не
            # доказывает - именно так на настоящем дереве и выглядел пропущенный перенос.
            $pairs = @([regex]::Matches($o, 'было ([0-9a-f]{16}) .*?стало ([0-9a-f]{16})'))
            $ok = $ok -and (@($pairs).Count -ge 1)
            foreach ($m in $pairs) { if ($m.Groups[1].Value -eq $m.Groups[2].Value) { $ok = $false } }
            # примета «лишнего»: названием считается только файл, которого в комплекте нет,
            # поэтому общие носители в этом примечании означают сломанную классификацию.
            $ok = $ok -and ($o -match 'лишнее, чего комплект не несёт: extra-tool\.exe') -and
                  ($o -notmatch 'лишнее, чего комплект не несёт: [^\r\n]*llama\.dll')
        }
        if (-not $ok) { $fails++ }
        Write-Host ("  {0}: rc={1} (ждём {2}) {3}" -f $c.n, $rc, $c.exp, $(if ($ok) { 'ок' } else { 'ПРОВАЛ' }))
        if (-not $ok) { Write-Host ('     ' + (($o -split "`r?`n" | Where-Object { $_ } | Select-Object -Last 2) -join ' | ')) }
    }
    Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ("kit576 selftest: входов={0} провалено={1}" -f $cases.Count, $fails)
    exit $(if ($fails) { 1 } else { 0 })
}

function Invoke-Assemble {
    if (-not (Test-Path -LiteralPath $SrcKit)) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет комплекта-источника {0}" -f $SrcKit); return 2
    }
    if (-not (Test-Path -LiteralPath (Join-Path $BuildDir 'bin'))) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет bin у сборки {0} - сборка не закончилась или путь неверный" -f $BuildDir); return 2
    }
    if (Test-Path -LiteralPath $DstKit) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: изделие {0} уже существует - удалить его или указать другой -DstKit" -f $DstKit); return 2
    }
    if ($RunStart -eq [datetime]::MinValue) {
        if (-not (Test-Path -LiteralPath $BuildLog)) {
            Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: -RunStart не задан, а лога {0} нет - начало сборки взять неоткуда" -f $BuildLog); return 2
        }
        $RunStart = (Get-Item -LiteralPath $BuildLog).CreationTime
        Write-Host ("начало сборки взято из времени создания лога: {0}" -f $RunStart.ToString('yyyy-MM-dd HH:mm:ss'))
    }
    $c = Get-Carriers $BuildDir $SrcKit
    if (@($c.take).Count -eq 0) {
        Write-Host "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одного общего llama-носителя - раскладка сборки и комплекта разошлась"; return 2
    }
    Write-Host ("носителей к замене: {0} (ждём не меньше 3)" -f @($c.take).Count)
    if (@($c.take).Count -lt 3) {
        Write-Host "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: носителей меньше трёх - link-стадия сборки не завершилась"; return 2
    }
    $stale = @($c.take | Where-Object { $_.src.LastWriteTime -lt $RunStart })
    foreach ($t in @($c.take)) {
        Write-Host ("  {0}: {1} Б, написан {2}{3}" -f $t.name, $t.src.Length,
                    $t.src.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss'),
                    $(if ($t.src.LastWriteTime -lt $RunStart) { ' - СТАРШЕ начала сборки' } else { '' }))
    }
    if (@($stale).Count) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {0} носителя(ей) старше начала сборки: {1}" -f `
            @($stale).Count, (($stale | ForEach-Object { $_.name }) -join ', ')); return 2
    }
    # имя есть в комплекте, но сборка его не писала: в изделии этот файл остался бы прежним,
    # поэтому отказ здесь был бы добрее, чем правда. Это находка (rc=1), а не провал мерки.
    if (@($c.missing).Count) {
        Write-Host ("НАХОДКА: в комплекте есть, а сборки этого файла нет: {0} - в изделии он останется старым" -f ($c.missing -join ', '))
    }
    if (@($c.extra).Count) {
        Write-Host ("примечание: в сборке есть лишнее, чего комплект не несёт: {0}" -f ($c.extra -join ', '))
    }

    Write-Host ("копирую раскладку: {0} -> {1}" -f $SrcKit, $DstKit)
    $rc = robocopy $SrcKit $DstKit /E /R:0 /W:0 /NFL /NDL /NJH /NJS /NP
    $rcCode = $LASTEXITCODE
    if ($rcCode -ge 8) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: robocopy rc={0} ({1})" -f $rcCode, (($rc | Select-Object -First 3) -join ' / ')); return 2
    }
    $table = @()
    $dstBin = Join-Path $DstKit 'bin'
    foreach ($t in @($c.take)) {
        $target = Join-Path $dstBin $t.name
        # «было» снимается ДО Copy-Item и именно по байтам, а не по FileInfo: кэш-объект,
        # прочитанный после записи, даёт хэш уже перенесённого файла, и пара «было/стало»
        # становится пустой мерой, которая не может провалиться (ловлено 15.11: все девять
        # носителей печатились одним и тем же хэшем).
        $before = if (Test-Path -LiteralPath $target) { H16 $target } else { 'нет файла' }
        Copy-Item -LiteralPath $t.src.FullName -Destination $target -Force
        $now = Get-Item -LiteralPath $target
        $table += [pscustomobject]@{
            name = $t.name; bytes = $now.Length; src = $t.src.FullName
            before = $before
            after  = H16 $now.FullName
            mtime  = $now.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
        }
    }
    Write-Host "=== заменённые носители"
    foreach ($t in $table) {
        Write-Host ("  {0}: {1} Б, было {2} -> стало {3}, {4}" -f $t.name, $t.bytes, $t.before, $t.after, $t.mtime)
    }
    # сколько носителей реально поменяли байты: ноль означает, что комплект уже нёс эти сборки,
    # и пересъём ничего не обновил бы - печатается числом, чтобы это видно было не глазами.
    $changed = @($table | Where-Object { $_.before -ne $_.after }).Count
    Write-Host ("байт носителей изменилось после переноса: {0} из {1}" -f $changed, @($table).Count)
    $bad = @($table | Where-Object { $_.after -ne (H16 $_.src) })
    if (@($bad).Count) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: {0} файл(ов) в изделии не равны сборке: {1}" -f @($bad).Count, (($bad | ForEach-Object { $_.name }) -join ', ')); return 2
    }
    if (-not (Test-Path -LiteralPath $Gguf)) {
        Write-Host ("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: GGUF {0} не читается - зонд на нём не запустится" -f $Gguf); return 2
    }
    Write-Host "=== изделие готово, команда стендового пересъёма (Шаг 3.3):"
    Write-Host ('pwsh -NoProfile -ExecutionPolicy Bypass -File ' +
        'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit572_foreign_ceiling_probe_2026-11-14.ps1 ' +
        "-KitDir $DstKit -Gguf $Gguf -Engine both -Windows 131072,163840 -All -AllowStandPaths -OutDir $OutDir")
    $rcRun = 0
    if (@($c.missing).Count) { $rcRun = 1 }
    return $rcRun
}

$code = Invoke-Assemble
exit $code
