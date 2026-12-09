# -*- coding: utf-8 -*-
<#
    Приёмка гейта «-Bundle не выдаёт зелёный вердикт на мёртвых ногах» (Шаг 3.4 плана)
    без единого запуска движка: берётся НАСТОЯЩИЙ бандл стенда, из него собираются три
    носителя - незамутнённый, с саботажем ног (все строки variants.jsonl переведены в
    rc=1/bad-arg, как это делает -SabotageAtt) и с логом, занятым на время упаковки другим
    процессом (файл открыт на FileShare.None - ровно то состояние, на котором удалённый
    прогон 15.11 потерял бандл), - и по каждому прогоняется только режим упаковки. Движок,
    GGUF и сеть не трогаются: меряется ровно тот код, который решает, каким кодом и с каким
    MANIFEST уедет бандл.

    Четвёртая поверхность - та, на которой читает получатель: архив распаковывается и
    меряется байтами (заголовок и EOCD), а потом тот же носитель читает независимая мера.
    Именно так проверяется, что не лёгший в архив файл не превращается в обвинение «архив
    правили после упаковки».

    Почему этого недостаточно в -SelfTest самого зонда: там Test-LegFiles проверяется как
    функция на заготовленных строках, а здесь проверяется вся цепочка Mode-Bundle - код
    возврата, факт записи MANIFEST, содержимое fail_reasons и то, что подпись ревизии
    зонда и sha256 файлов доезжают до настоящего носителя (а не только до подменного).

    Коды: 0 - приёмка пройдена; 1 - находка (гейт не сработал, либо сработал там, где
    не должен, либо подпись не сошлась); 2 - проверка не состоялась (нет зонда, комплекта,
    исходного бандла, в исходном бандле нет прошедших строк, pwsh/python не запустились).
#>
#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$Probe = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit572_foreign_ceiling_probe_2026-11-14.ps1',
    [string]$KitDir = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit',
    [string]$Src = 'E:\tmp\kit-probe-stand',
    [string]$Work = 'E:\tmp\p572-sabotage',
    [string]$ReadBundle = 'C:\Users\eXample\.qoder\skills\strata-foreign-hardware-tuning\scripts\read_bundle.py',
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$script:Fail = New-Object System.Collections.Generic.List[string]
$script:Stop = New-Object System.Collections.Generic.List[string]
function Say([string]$m) { Write-Host $m }
function Fail([string]$m) { $script:Fail.Add($m); Write-Host "[FIND] $m" }
function Stop([string]$m) { $script:Stop.Add($m); Write-Host "[FAIL] $m" }
function Chk([string]$name, $got, [string]$want) {
    # Пустой вход не должен читаться как совпадение: без этого пустая строка равна пустой
    # строке и контроль зелёный там, где зонд вообще ничего не вернул.
    if (-not $want) { throw "Chk '$name': пустое ожидаемое значение" }
    if ([string]$got -eq $want) { Say "  ok   $name" }
    else {
        $script:Fail.Add("${name}: получено «$got», ожидалось «$want»")
        Say "  FAIL $name : получено «$got», ожидалось «$want»"
    }
}

function Invoke-ProbeBundle {
    <# Только упаковка: -Bundle читает OutDir и пишет MANIFEST+zip. -AllowStandPaths здесь
       обязателен - бандл снят на нашем же стенде, и его отпечатки должны уехать в
       MANIFEST.stand_path_hits, а не остановить меру на первом же файле. #>
    param([string]$outDir)
    if (-not (Get-Command pwsh -ErrorAction SilentlyContinue)) { return $null }
    $out = & pwsh -NoProfile -File $Probe -Bundle -KitDir $KitDir -OutDir $outDir -AllowStandPaths 2>&1
    return [pscustomobject]@{ rc = $LASTEXITCODE; text = ($out -join "`n") }
}

function Copy-Bundle {
    param([string]$from, [string]$to)
    if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $to | Out-Null
    Get-ChildItem -LiteralPath $from -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring($from.Length + 1)
        $dst = Join-Path $to $rel
        $parent = Split-Path $dst -Parent
        if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        Copy-Item -LiteralPath $_.FullName -Destination $dst -Force
    }
    # MANIFEST прежней упаковки - не подпись этого бандла: режим -Bundle перепишет его,
    # а читатель не должен видеть файл, переживший пересборку носителя.
    $m = Join-Path $to 'MANIFEST.json'
    if (Test-Path -LiteralPath $m) { Remove-Item -LiteralPath $m -Force }
}

function Sabotage-Legs {
    <# Ровно то, что оставляет мусорное значение --att-mb: строки ног на месте (файл не пуст),
       но ни одна не прошла. Саботаж по числу строк ничего бы не проверял - гейт обязан
       смотреть на rc, а не на размер файла. #>
    param([string]$dir, [switch]$Empty)
    $p = Join-Path $dir 'variants.jsonl'
    if ($Empty) { Set-Content -LiteralPath $p -Value '' -Encoding UTF8; return }
    $rows = @(Get-Content -LiteralPath $p | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
    if (-not $rows.Count) { throw "в $p нет строк - саботаж нечего накладывать" }
    $lines = foreach ($r in $rows) {
        $r.rc = 1
        $r.reason = 'bad-arg'
        $r.pp_tok_s = $null
        $r.tg_tok_s = $null
        $r | ConvertTo-Json -Compress -Depth 6
    }
    Set-Content -LiteralPath $p -Value $lines -Encoding UTF8
}

function Get-Manifest {
    param([string]$dir)
    $p = Join-Path $dir 'MANIFEST.json'
    if (-not (Test-Path -LiteralPath $p)) { return $null }
    return (Get-Content -LiteralPath $p -Raw | ConvertFrom-Json)
}

function Test-LegFinding {
    # Предикат «MANIFEST записал находку о мёртвых/отсутствующих ногах». Один и тот же код
    # служит и ожиданием (саботаж), и контролем (зелёный бандл не должен его давать).
    param($man)
    if (-not $man) { return $false }
    $r = @($man.fail_reasons)
    return [bool](@($r | Where-Object { "$_" -match 'ни одной прошедшей|пуст:' }).Count)
}

function Get-Integrity {
    <# Проверка подписи на настоящем носителе: каждый файл из MANIFEST обязан совпасть
       байтами и sha256, а каждый файл на диске - быть подписанным. Это тот же смысл, что
       читает получатель в read_bundle.py, только сверенный здесь, до отправки. #>
    param([string]$dir, $man)
    $bad = @()
    $listed = @{}
    foreach ($e in @($man.files)) {
        if ($e -and $e.path) { $listed["$($e.path)" -replace '\\', '/'] = $e }
    }
    foreach ($kv in $listed.GetEnumerator()) {
        $full = Join-Path $dir ($kv.Key -replace '/', '\')
        if (-not (Test-Path -LiteralPath $full)) { $bad += "нет подписанного файла $($kv.Key)"; continue }
        # Пустой sha256 - это запись зонда о несостоявшейся съёмке (файл занят живым
        # движком), а не подделка содержимого: у неё свой контроль ниже, и сверять тут
        # не с чем.
        if (-not $kv.Value.sha256) { continue }
        $h = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLower()
        if ($h -ne "$($kv.Value.sha256)".ToLower()) { $bad += "sha256 разошёлся: $($kv.Key)" }
        if ([long]$kv.Value.bytes -ne (Get-Item -LiteralPath $full).Length) { $bad += "байты разошлись: $($kv.Key)" }
    }
    $onDisk = @(Get-ChildItem -LiteralPath $dir -Recurse -File | Where-Object { $_.Name -ne 'MANIFEST.json' })
    foreach ($f in $onDisk) {
        $rel = ($f.FullName.Substring($dir.Length + 1) -replace '\\', '/')
        if (-not $listed.ContainsKey($rel)) { $bad += "файл на диске не подписан: $rel" }
    }
    return $bad
}

function Get-ZipFacts {
    <# Архив меряется по байтам, а не по коду возврата упаковки: «зонд вернул находку» не
       доказывает, что внутри настоящий zip, а не tar под расширением .zip, и не доказывает,
       что нужные носители в него легли. Заголовок PK и EOCD 504b0506 ровно за 22 байта до
       конца - то же, чем сверяются windows-артефакты в Actions. #>
    param([string]$zipPath)
    Add-Type -AssemblyName System.IO.Compression | Out-Null
    $bytes = [System.IO.File]::ReadAllBytes($zipPath)
    if ($bytes.Length -lt 22) {
        return [pscustomobject]@{ sig = 'маломерный:' + $bytes.Length; names = @(); bytes = $bytes.Length }
    }
    $head = [System.Text.Encoding]::ASCII.GetString($bytes[0..1])
    $tail = ($bytes[($bytes.Length - 22)..($bytes.Length - 19)] | ForEach-Object { $_.ToString('x2') }) -join ''
    if ("$head|$tail" -ne 'PK|504b0506') {
        # Это не zip: листинг записей не откроется, и мера обязана назвать причину
        # подписью байтов, а не исключением архиватора - иначе проверка битого
        # носителя не состоялась бы, а не прошла «зелёно».
        return [pscustomobject]@{ sig = "$head|$tail"; names = @(); bytes = $bytes.Length }
    }
    $fs = [System.IO.File]::Open($zipPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read,
                                 ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
    try {
        $archive = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Read)
        try { $names = @($archive.Entries | ForEach-Object { $_.FullName }) } finally { $archive.Dispose() }
    } finally { $fs.Dispose() }
    return [pscustomobject]@{ sig = "$head|$tail"; names = $names; bytes = $bytes.Length }
}

function Preflight {
    if (-not (Test-Path -LiteralPath $Probe)) { Stop "нет зонда: $Probe"; return $false }
    foreach ($need in 'bin\strata-q36.exe', 'kit\detect.py', 'kit\recommend.py') {
        if (-not (Test-Path -LiteralPath (Join-Path $KitDir $need))) { Stop "в комплекте нет $need : $KitDir"; return $false }
    }
    if (-not (Get-Command pwsh -ErrorAction SilentlyContinue)) { Stop 'нет pwsh: упаковку нечем прогнать'; return $false }
    $ceil = Join-Path $Src 'ceiling.jsonl'
    $var = Join-Path $Src 'variants.jsonl'
    foreach ($p in $ceil, $var) {
        if (-not (Test-Path -LiteralPath $p)) { Stop "в исходном бандле нет $p : $Src"; return $false }
    }
    $okRows = @(Get-Content -LiteralPath $ceil | Where-Object { $_.Trim() } |
                ForEach-Object { $_ | ConvertFrom-Json } | Where-Object { [int]$_.rc -eq 0 })
    if (-not $okRows.Count) { Stop 'в исходном ceiling.jsonl нет ни одной прошедшей ступени: незачем от чего-то отличать саботаж'; return $false }
    $okLegs = @(Get-Content -LiteralPath $var | Where-Object { $_.Trim() } |
                ForEach-Object { $_ | ConvertFrom-Json } | Where-Object { [int]$_.rc -eq 0 })
    if (-not $okLegs.Count) { Stop 'в исходном variants.jsonl все ноги и так проваленные: саботаж неотличим от контроля'; return $false }
    return $true
}

function Invoke-Acceptance {
    if (-not (Preflight)) { return 2 }
    New-Item -ItemType Directory -Force -Path $Work | Out-Null

    # --- контроль 1: незамутнённый бандл обязан пройти упаковку без находок о ногах ---
    $green = Join-Path $Work 'g\bundle'
    Copy-Bundle -from $Src -to $green
    $g = Invoke-ProbeBundle $green
    if (-not $g) { Stop 'pwsh не запустился на -Bundle (зелёный контроль)'; return 2 }
    Say "зелёный контроль: rc зонда=$($g.rc)"
    Chk 'зелёный бандл упакован без находок' $g.rc '0'
    $gm = Get-Manifest $green
    if (-not $gm) { Stop 'после -Bundle в зелёном бандле нет MANIFEST.json'; return 2 }
    Chk 'MANIFEST зелёного бандла: rc' $gm.rc '0'
    Chk 'MANIFEST зелёного бандла: находок о ногах нет' (Test-LegFinding $gm) 'False'
    # Подпись ревизии зонда - поле, добавленное этой правкой; на настоящем носителе оно
    # здесь проверяется впервые (в -SelfTest это юнит, а не запись в файл).
    $want16 = (Get-FileHash -LiteralPath $Probe -Algorithm SHA256).Hash.ToLower().Substring(0, 16)
    Chk 'MANIFEST подписан sha256 самого зонда' $gm.probe_sha256_16 $want16
    Chk 'MANIFEST подписан байтами самого зонда' $gm.probe_bytes ([string](Get-Item -LiteralPath $Probe).Length)
    $gi = @(Get-Integrity $green $gm)
    Chk 'целостность настоящего бандла: расхождений подписи нет' ($gi.Count) '0'
    foreach ($b in $gi) { Fail "подпись бандла: $b" }
    $zip = @(Get-ChildItem -LiteralPath (Split-Path $green -Parent) -Filter 'kit-probe-*.zip' -File)
    Chk 'зелёный бандл: архив собран' ($zip.Count -gt 0) 'True'
    if ($zip.Count) {
        # Упаковку пишет сам зонд, а не Compress-Archive: формат доказывается байтами, иначе
        # «архив собран» означало бы лишь «файл с расширением .zip создан».
        $zg = Get-ZipFacts $zip[0].FullName
        Chk 'зелёный бандл: архив - настоящий zip по заголовку и EOCD' $zg.sig 'PK|504b0506'
        Chk 'зелёный бандл: в архив легли все носители дерева' (@($zg.names).Count) `
            ([string]@(Get-ChildItem -LiteralPath $green -Recurse -File).Count)
    }

    # --- саботаж: ноги провалены все, потолок жив ---
    $sab = Join-Path $Work 's\bundle'
    Copy-Bundle -from $Src -to $sab
    try { Sabotage-Legs $sab } catch { Stop "саботаж не наложился: $($_.Exception.Message)"; return 2 }
    $s = Invoke-ProbeBundle $sab
    if (-not $s) { Stop 'pwsh не запустился на -Bundle (саботаж)'; return 2 }
    Say "саботаж ног: rc зонда=$($s.rc)"
    if ($s.rc -eq 0) { Fail 'гейт не сработал: -Bundle вернул 0 на бандле, где ни одна нога не прошла' }
    Chk 'саботаж ног: код возврата - находка' $s.rc '1'
    $sm = Get-Manifest $sab
    if (-not $sm) { Stop 'после -Bundle в саботированном бандле нет MANIFEST.json'; return 2 }
    Chk 'MANIFEST саботажа: rc' $sm.rc '1'
    Chk 'MANIFEST саботажа: находка о ногах записана' (Test-LegFinding $sm) 'True'
    Chk 'MANIFEST саботажа: бандл не назван снятым' ($sm.rc -eq 0) 'False'
    Chk 'вывод зонда: строка вердикта про находки' ($s.text -match 'бандл не зелёный') 'True'

    # --- независимая мера читает тот же носитель ---
    if (-not (Test-Path -LiteralPath $ReadBundle)) { Stop "нет меры: $ReadBundle" ; return 2 }
    $pyOut = & python -X utf8 $ReadBundle $sab 2>&1
    $pyRc = $LASTEXITCODE
    $pyText = ($pyOut -join "`n")
    Say "read_bundle на саботаже: rc=$pyRc"
    Chk 'независимая мера: тот же носитель даёт находку' $pyRc '1'
    Chk 'независимая мера: названа причина' ($pyText -match 'ни одной прошедшей') 'True'
    Chk 'независимая мера: подпись совпала (целостность не приплелась)' ($pyText -match 'не совпал с подписью') 'False'

    # --- саботаж 2: во время упаковки лог занят живым движком ---------------------------------
    # Полевой прогон 15.11 (RTX 5080): Get-FileHash споткнулся о logs\smoke-server.err.log,
    # который всё ещё дописывал не убитый толково сервер, исключение оборвало -Bundle и
    # бандл не уехал вообще. Теперь хэш снимается устойчиво, неудача становится записью
    # hash_error, а упаковка обязана дойти до архива с находкой.
    $lk = Join-Path $Work 'l\bundle'
    Copy-Bundle -from $Src -to $lk
    $logs = @(Get-ChildItem -LiteralPath (Join-Path $lk 'logs') -File -ErrorAction SilentlyContinue)
    if (-not $logs.Count) { Stop "в бандле нет логов: занятие файла не смоделировать ($Src\logs)" }
    else {
        $victim = $logs | Sort-Object Name | Select-Object -First 1
        $handle = $null
        $l = $null
        try {
            $handle = [System.IO.File]::Open($victim.FullName, 'Open', 'ReadWrite', 'None')
            $l = Invoke-ProbeBundle $lk
        } catch { Stop "занятие файла не наложилось: $($_.Exception.Message)" }
        finally { if ($handle) { $handle.Dispose() } }
        if (-not $l) { Stop 'pwsh не запустился на -Bundle (занятие файла)' }
        else {
            Say "занятие файла ($($victim.Name)): rc зонда=$($l.rc)"
            Chk 'занятие файла: упаковка не прервана, код - находка' $l.rc '1'
            $lm = Get-Manifest $lk
            if (-not $lm) { Stop 'после -Bundle в бандле с занятым файлом нет MANIFEST.json'; return 2 }
            $rel = 'logs/' + $victim.Name
            $ent = @($lm.files | Where-Object { ("$($_.path)" -replace '\\', '/') -eq $rel })
            Chk 'занятие файла: подпись содержит именно этот файл' ($ent.Count) '1'
            Chk 'занятие файла: хэш записан как отсутствие, а не как выдумка' (`
                 ([bool]$ent[0].sha256)) 'False'
            Chk 'занятие файла: причина неудачи записана в подпись' (`
                 ([bool]$ent[0].hash_error)) 'True'
            Chk 'занятие файла: находка попала в fail_reasons' (`
                 (@($lm.fail_reasons | Where-Object { "$_" -match 'хэш не снят' }).Count -ge 1)) 'True'
            Chk 'занятие файла: бандл не назван снятым' ($lm.rc -eq 0) 'False'
            $zipLk = @(Get-ChildItem -LiteralPath (Split-Path $lk -Parent) -Filter 'kit-probe-*.zip' -File)
            Chk 'занятие файла: архив всё равно собран' ($zipLk.Count -gt 0) 'True'
            Chk 'занятие файла: не лёгший носитель записан в подпись до упаковки' (`
                 (@([string[]]$lm.zip_skipped) -contains $rel)) 'True'
            if ($zipLk.Count) {
                # Меряется ровно то, из-за чего удалённый прогон 15.11 остался без бандла:
                # архив обязан быть собранным, настоящим zip и на один носитель короче
                # дерева - без занятого файла, а не с его незафиксированным содержимым.
                $zl = Get-ZipFacts $zipLk[0].FullName
                Chk 'занятие файла: архив - настоящий zip по заголовку и EOCD' $zl.sig 'PK|504b0506'
                Chk 'занятие файла: занятый лог в архив не лёг' (`
                     (@($zl.names | Where-Object { $_ -eq $rel }).Count)) '0'
                Chk 'занятие файла: прочих носителей в архиве ровно на один меньше, чем на диске' `
                    (@($zl.names).Count) ([string]((@(Get-ChildItem -LiteralPath $lk -Recurse -File).Count) - 1))
            }
            $li = @(Get-Integrity $lk $lm)
            Chk 'занятие файла: прочих расхождений подпись не добавила' ($li.Count) '0'
            foreach ($b in $li) { Fail "подпись бандла с занятым файлом: $b" }
            # Мера получателя читает УЖЕ упакованный носитель: занятие к этому моменту снято,
            # но sha256 в подписи так и остался пустым.
            $pyLk = & python -X utf8 $ReadBundle $lk 2>&1
            $pyLkRc = $LASTEXITCODE
            $pyLkText = ($pyLk -join "`n")
            Say "read_bundle на бандле с занятым файлом: rc=$pyLkRc"
            Chk 'независимая мера: носитель с неподписанным файлом - находка' $pyLkRc '1'
            Chk 'независимая мера: неудача съёмки хэша названа' (`
                 ($pyLkText -match 'хэш при упаковке не снят')) 'True'
            Chk 'независимая мера: отсутствие подписи не прочитано как расхождение' (`
                 ($pyLkText -match 'не совпал с подписью')) 'False'
            # Получатель читает НЕ дерево зонда, а распакованный архив: именно там не лёгший
            # файл отсутствует физически. Мера обязана назвать это «не зафиксировано», а не
            # обвинить перенос в правке бандла после упаковки.
            $ext = Join-Path $Work 'u\bundle'
            if (Test-Path -LiteralPath $ext) { Remove-Item -LiteralPath $ext -Recurse -Force }
            Add-Type -AssemblyName System.IO.Compression.FileSystem | Out-Null
            [System.IO.Compression.ZipFile]::ExtractToDirectory($zipLk[0].FullName, $ext)
            Chk 'распаковка: не лёгший носитель в архиве действительно отсутствует' `
                (Test-Path -LiteralPath (Join-Path $ext ($rel -replace '/', '\'))) 'False'
            $pyU = & python -X utf8 $ReadBundle $ext 2>&1
            $pyURc = $LASTEXITCODE
            $pyUText = ($pyU -join "`n")
            Say "read_bundle на распакованном архиве: rc=$pyURc"
            Chk 'распакованный бандл: тот же носитель даёт находку' $pyURc '1'
            Chk 'распакованный бандл: отсутствие названо неснятым хэшем' `
                ($pyUText -match 'не лёг в архив') 'True'
            Chk 'распакованный бандл: отсутствие не прочитано как правка архива' `
                ($pyUText -match 'архив дополняли или вырезали') 'False'
        }
    }

    return (Get-ResultRc)
}

function Get-ResultRc {
    if (@($script:Stop).Count) { return 2 }
    if (@($script:Fail).Count) { return 1 }
    return 0
}

function Invoke-SelfTest {
    # Саботаж-контроль самой меры: предикат находки обязан быть ЛОЖНЫМ на зелёном бандле
    # (иначе «гейт сработал» ничего не утверждает) и ИСТИННЫМ на пустом файле ног.
    if (-not (Preflight)) { return 2 }
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    $t = Join-Path $Work 'st\bundle'
    Copy-Bundle -from $Src -to $t
    $r = Invoke-ProbeBundle $t
    if (-not $r) { Stop 'pwsh не запустился'; return 2 }
    Chk 'selftest: зелёный бандл упакован' $r.rc '0'
    Chk 'selftest: предикат находки ложен на зелёном' (Test-LegFinding (Get-Manifest $t)) 'False'
    # Мерка формата обязана различать настоящий архив и файл с расширением .zip: без
    # посаженного входа она проверяла бы только собственный текст.
    $zt = @(Get-ChildItem -LiteralPath (Split-Path $t -Parent) -Filter 'kit-probe-*.zip' -File)
    if (-not $zt.Count) { Stop 'selftest: архив зелёного контроля не найден - формат мерить нечем'; return 2 }
    $zf = Get-ZipFacts $zt[0].FullName
    Chk 'selftest: формат настоящего архива опознан' $zf.sig 'PK|504b0506'
    Chk 'selftest: записи настоящего архива перечисляются' (@($zf.names).Count -gt 1) 'True'
    $fake = Join-Path $Work 'st\ne-zip.zip'
    Set-Content -LiteralPath $fake -Value 'это не архив вообще' -Encoding UTF8
    $zfBad = Get-ZipFacts $fake
    Chk 'selftest: файл с расширением .zip опознан как не архив' ($zfBad.sig -eq 'PK|504b0506') 'False'
    Chk 'selftest: битый носитель перечислен пустым, а не исключением' (@($zfBad.names).Count) '0'
    try { Sabotage-Legs $t -Empty } catch { Stop "саботаж не наложился: $($_.Exception.Message)"; return 2 }
    $r2 = Invoke-ProbeBundle $t
    Chk 'selftest: пустой файл ног - код 1' $r2.rc '1'
    Chk 'selftest: предикат находки истинен на пустом файле' (Test-LegFinding (Get-Manifest $t)) 'True'
    # Проверка не должна состояться молча: несуществующий исходный бандл - это rc=2.
    # Список остановок при этом снимается и восстанавливается: иначе контроль, который
    # ОБЯЗАН дать остановку, leave след в собственном вердикте и вся мера краснеет сама.
    $old = $Src
    $savedStop = @($script:Stop)
    $script:Stop.Clear()
    $Script:Src = (Join-Path $Work 'zzz-net-takogo')
    $rc3 = Preflight
    $refused = @($script:Stop).Count
    $script:Stop.Clear()
    foreach ($s in $savedStop) { [void]$script:Stop.Add($s) }
    $Script:Src = $old
    Chk 'selftest: отсутствующий исход - проверка не состоялась' ([bool]$rc3) 'False'
    Chk 'selftest: отказ назван, а не молча проигнорирован' ($refused -ge 1) 'True'
    Chk 'selftest: контроль отказа не красит вердикт меры' (Get-ResultRc) '0'
    return (Get-ResultRc)
}

if ($SelfTest) { $code = Invoke-SelfTest } else { $code = Invoke-Acceptance }
Say ("находок: {0}, несостоялось: {1}" -f @($script:Fail).Count, @($script:Stop).Count)
foreach ($f in $script:Fail) { Say "  - $f" }
foreach ($f in $script:Stop) { Say "  - $f" }
Say "вердикт: $(if ($code -eq 0) { 'приёмка пройдена' } elseif ($code -eq 1) { 'находки' } else { 'проверка не состоялась' })"
exit $code
