#Requires -Version 7.0
<#
.SYNOPSIS
    Финальная приёмка DoD 1-5 второго цикла синка 16.11 - одним прогоном, по факту файлов и git.
.DESCRIPTION
    Носитель ничего не чинит и не доделывает: только меряет. Секции по номерам DoD плана
    rosy-glen-linnet.md. Коды: 0 - все DoD приняты; 1 - есть ПРОВАЛ; 2 - артефакта ещё нет,
    проверка не состоялась. check_body.py в этом дереве не живёт (репозиторий Tezam), поэтому
    цифры тела коммита сверяются построчно против git show --numstat (функция Test-BodyNumstat).
#>
[CmdletBinding()]
param(
    # Пути сборки и тег - параметрами только ради одного: доказать зелёную ветку d3_markers
    # боевым прогоном на дереве первого цикла, пока второго комплекта нет. Остальные секции
    # меряют плановые артефакты второго цикла и от этих параметров не зависят.
    [string]$Tag = 'sync1636',
    [string]$StrataBuild = 'F:\tmp\sync1636-build-strata',
    [string]$LlamaBuild = 'F:\tmp\sync1636-build-llama'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Engine = 'C:\Projects\Strata-3060Ti\engine'
$Kit    = 'C:\Projects\Strata-3060Ti\llama-kit'
$Store  = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$Report = Join-Path $Store 'report-sync-2026-11-16.md'
$KitLog = Join-Path $Store 'kit502-local-build.log'
$LiveLog = Join-Path $Store 'sync1636-live-2026-11-16.log'
$Leak   = 'E:\eXample\Documents\Source\Github\leakcheck\leakcheck.py'
$Py     = Join-Path $Engine '.venv\Scripts\python.exe'
$LlamaBin    = Join-Path $LlamaBuild 'bin'
$PyUtf = @('-X', 'utf8')
$Pwsh = 'C:\Program Files\PowerShell\7\pwsh.exe'
$MarkersGate = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\sync1740_markers_gate_2026-11-16.ps1'

$script:results = [ordered]@{}
function Add-Verdict([string]$id, [string]$state, [string]$note) {
    $script:results[$id] = @{ state = $state; note = $note }
    Write-Host ("  [{0}] {1} - {2}" -f $state, $id, $note)
}

Write-Host '=== DoD 1: синхронность баз ==='
foreach ($t in @(
    @{ r = $Engine; l = 'main';           u = 'upstream/main';  pin = '74da7cf82' },
    @{ r = $Kit;    l = 'kit-all-sync';   u = 'origin/master';  pin = 'c5645b4a6' },
    @{ r = $Kit;    l = 'master';         u = 'origin/master';  pin = '42d80425a' })) {
    $rl = git -C $t.r rev-list --left-right --count "$($t.u)...$($t.l)" 2>$null
    $tip = git -C $t.r rev-parse --short $t.l 2>$null
    if (-not $rl) { Add-Verdict "d1_$($t.l)" 'НЕТ ВХОДА' "rev-list по $($t.u)...$($t.l) не ответил"; continue }
    $left, $behind = ($rl -split '\s+')
    $dirty = @(git -C $t.r status --porcelain).Count
    # pin - плановый мерж-коммит; tip обязан его содержать, но не обязан ему равняться
    # (после мержа идут ритуальные правки: дефект -TextGate, витрина).
    git -C $t.r merge-base --is-ancestor $t.pin $t.l 2>$null
    if ($LASTEXITCODE -ne 0) { Add-Verdict "d1_$($t.l)" 'ПРОВАЛ' "плановый $($t.pin) не предок tip=$tip ветки $($t.l)" }
    elseif ([int]$left -ne 0) { Add-Verdict "d1_$($t.l)" 'ПРОВАЛ' "локальная ветка отстаёт от базы на $left" }
    elseif ($dirty -ne 0) { Add-Verdict "d1_$($t.l)" 'ПРОВАЛ' "дерево грязное ($dirty записей)" }
    else { Add-Verdict "d1_$($t.l)" 'OK' "tip=$tip содержит плановый $($t.pin), база влита (позади 0), впереди $behind, дерево чисто" }
}

Write-Host '=== DoD 2: таблица вердиктов в отчёте + доказательство реверта ==='
if (-not (Test-Path -LiteralPath $Report)) { Add-Verdict 'd2_report' 'НЕТ ВХОДА' "нет $Report" }
else {
    $txt = Get-Content -LiteralPath $Report -Raw -Encoding UTF8
    $sec = ($txt -split '(?m)^## ')[1..99] | Where-Object { $_ -like '10.*' } | Select-Object -First 1
    $rows = @($sec -split "`n" | Where-Object { $_ -match '^\|' -and $_ -match 'нужен|уже в апстриме|мёртв|конфликт' })
    if ($rows.Count -ge 13) { Add-Verdict 'd2_table' 'OK' "строк вердиктов в секции 10: $($rows.Count)" }
    else { Add-Verdict 'd2_table' 'ПРОВАЛ' "строк вердиктов: $($rows.Count) (< 13)" }
    $a = git -C $Kit rev-parse d9eed0832:src/llama-mmap.cpp 2>$null
    $b = git -C $Kit rev-parse HEAD:src/llama-mmap.cpp 2>$null
    if ($a -and $a -eq $b) { Add-Verdict 'd2_revert' 'OK' "blob HEAD llama-mmap.cpp = $b = blob реверта (эффект жив, перенакладывать не надо)" }
    else { Add-Verdict 'd2_revert' 'ПРОВАЛ' "blob HEAD=$b против реверта=$a" }
}

Write-Host '=== DoD 3: сборка kit502 вторым циклом ==='
# свежесть журнала определяется вхождением путей второго цикла: первый цикл писал тот же
# канонический путь под WorkDir=E:\tmp\sync1622.
# Правка 16.11 (второй цикл): прежняя текстовая мерка по журналу kit502 ловила «this_run=True»
# и «собрано и доказано» в тикающем выводе, которого в итоговом логе нет - маркеры живут в
# носителях: build-measure.json (this_run, result, cuda_edges) и stdout стадии build-kit.out
# (строки «CUDA-рёбер N ... Release»). Гадать по отсутствию строк нельзя: молчаливый зелёный
# на несуществующем паттерне ровно та ложная приёмка, от которой гейт защищает.
$MeasureJson = 'F:\tmp\sync1636-dist\build-measure.json'
$BuildKitOut = 'E:\tmp\sync1636\build-kit.out'
if (-not (Test-Path -LiteralPath $KitLog)) { Add-Verdict 'd3_kit502' 'НЕТ ВХОДА' "нет $KitLog" }
elseif (-not (Test-Path -LiteralPath $MeasureJson)) { Add-Verdict 'd3_kit502' 'НЕТ ВХОДА' "нет $MeasureJson (шаг 2 не дошёл до мер)" }
elseif (-not (Test-Path -LiteralPath $BuildKitOut)) { Add-Verdict 'd3_kit502' 'НЕТ ВХОДА' "нет $BuildKitOut (лог стадии build_kit)" }
else {
    $k = Get-Content -LiteralPath $KitLog -Raw -Encoding UTF8
    if ($k -notmatch 'sync1636') { Add-Verdict 'd3_kit502' 'НЕТ ВХОДА' 'журнал Store - не второго цикла (нет упоминаний sync1636)' }
    else {
        $m = Get-Content -LiteralPath $MeasureJson -Raw | ConvertFrom-Json
        $bins = @($m.binaries)
        $tr = @($bins | Where-Object { $_.this_run -eq $true }).Count
        $edges = @($m.cuda_edges.PSObject.Properties | Where-Object { [int]$_.Value -gt 0 }).Count
        $bk = Get-Content -LiteralPath $BuildKitOut -Raw -Encoding UTF8
        $cg = $bk -match 'CUDA-рёбер \d+ \((STRATA_ENABLE_CUDA|GGML_CUDA)=ON, Release\)' -and $bk -notmatch 'ОТКАЗ'
        $res = ($m.result -eq 'собрано и доказано')
        $st = Test-Path -LiteralPath 'E:\tmp\sync1636\selftest.out'
        $stOk = $st -and ((Get-Content -LiteralPath 'E:\tmp\sync1636\selftest.out' -Raw) -match '128/128 контролей пройдено')
        if ($cg -and $tr -eq $bins.Count -and $tr -ge 4 -and $edges -ge 2 -and $res -and $stOk) {
            Add-Verdict 'd3_kit502' 'OK' ("build-measure: this_run {0}/{1}, рёбра {2} движков>0, result верный; CUDA-рёбер/Release в build-kit.out; SelfTest 128/128" -f $tr, $bins.Count, $edges)
        }
        else { Add-Verdict 'd3_kit502' 'ПРОВАЛ' "CudaGraph=$cg this_run=$tr/$($bins.Count) рёбра=$edges (ждём >=2) result=$res selftest=$stOk" }
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $StrataBuild 'strata-q36.exe'))) { Add-Verdict 'd3_markers' 'НЕТ ВХОДА' "нет $StrataBuild (шаг 2 не проходил)" }
elseif (-not (Test-Path -LiteralPath $MarkersGate)) { Add-Verdict 'd3_markers' 'НЕТ ВХОДА' "нет носителя гейта $MarkersGate" }
else {
    # Дублирующая inline-мерка 16.11 держала 24/24 и 5/5 в тексте и глохла бы на разросшемся
    # реестре; единый носитель sync1740 читает ожидания из patch-markers.json и сам различает
    # rc 0/1/2. Здесь только его вызов и разбор кода.
    $gateOut = Join-Path $env:TEMP 'sync1700-markers-gate.out'
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $Pwsh; $psi.UseShellExecute = $false
    foreach ($a in @('-NoProfile', '-File', $MarkersGate, '-Tag', $Tag,
                     '-BuildStrata', $StrataBuild, '-BuildLlama', $LlamaBin)) { $psi.ArgumentList.Add($a) }
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $outTxt = $p.StandardOutput.ReadToEnd(); $errTxt = $p.StandardError.ReadToEnd(); $p.WaitForExit()
    $rcg = $p.ExitCode
    Set-Content -LiteralPath $gateOut -Value ($outTxt + "`r`n--- stderr ---`r`n" + $errTxt) -Encoding UTF8
    $tail = @(($outTxt -split "`r?`n") | Where-Object { $_ -match 'OK|ПРОВАЛ|НЕТ ВХОДА|НЕ СОСТОЯЛ' }) | Select-Object -Last 4
    if ($rcg -eq 0) { Add-Verdict 'd3_markers' 'OK' "носитель sync1740 rc=0; $($tail -join ' / ')" }
    elseif ($rcg -eq 2) { Add-Verdict 'd3_markers' 'НЕТ ВХОДА' "носитель sync1740 rc=2 (проверка не состоялась); $($tail -join ' / ')" }
    else { Add-Verdict 'd3_markers' 'ПРОВАЛ' "носитель sync1740 rc=$rcg; подробности: $gateOut" }
}

Write-Host '=== DoD 4: живость (sync1640) ==='
if (-not (Test-Path -LiteralPath $LiveLog)) { Add-Verdict 'd4_live' 'НЕТ ВХОДА' "нет $LiveLog (шаг 3 не проходил)" }
else {
    $t = Get-Content -LiteralPath $LiveLog -Raw -Encoding UTF8
    if ($t -match 'ПРОВЕРКА НЕ СОСТОЯЛАСЬ') { Add-Verdict 'd4_live' 'НЕТ ВХОДА' 'в Store только префлайт-журнал, полного прогона шага 3 ещё не было' }
    else {
        $ok = @('A_props_4k', 'B_live4k', 'C_live96k', 'D_llama') |
            Where-Object { $t -match "(?m)^.*$_\s+OK\s*$" }
        $win = $t -match 'n_ctx=4096' -and $t -match 'n_ctx=512'
        if ($ok.Count -eq 4 -and $win) { Add-Verdict 'd4_live' 'OK' 'блока A-D OK, окна в логе 4096 и 512 подтверждены' }
        else { Add-Verdict 'd4_live' 'ПРОВАЛ' "OK-блоков: $($ok.Count)/4, окна=$win" }
    }
}

Write-Host '=== DoD 5: витрина, ритуал, пуши ==='
$ru = git -C $Engine log -1 --format='%H %h %s' -- packaging/kit/README.ru.md 2>$null
$en = git -C $Engine log -1 --format='%H' -- packaging/kit/README.en.md 2>$null
$headHash = git -C $Engine rev-parse HEAD 2>$null
if (-not $ru) { Add-Verdict 'd5_showcase' 'НЕТ ВХОДА' 'нет коммита README.ru.md' }
elseif (($ru -split ' ')[0] -ne $en) { Add-Verdict 'd5_showcase' 'ПРОВАЛ' 'RU и EN изменены разными коммитами' }
elseif ($ru -notmatch 'витрин') { Add-Verdict 'd5_showcase' 'НЕТ ВХОДА' "витрина вторым циклом ещё не закоммичена (последний коммит пары: $($ru -replace '^\S+ \S+ ', ''))" }
else {
    $h = ($ru -split ' ')[0]
    # Замер 16.11 (первый зелёный прогон витрины): git в pwsh отдаёт тело МАССИВОМ СТРОК, а
    # `-notmatch` по массиву — построчный фильтр (истина, если нашлась хоть одна несовпадающая
    # строка). Из-за этого каждое имя из numstat считалось расхождением, хотя (+17/-0)/(+18/-0)
    # в теле стояли верно. Склеиваю тело в одну строку до сверки.
    $body = @((git -C $Engine log -1 --format=%B $h)) -join "`n"
    $bodyFile = Join-Path $env:TEMP ("d5body_{0}.txt" -f $h.Substring(0, 8))
    [IO.File]::WriteAllText($bodyFile, $body, [Text.UTF8Encoding]::new($false))
    $lk = & $Py @($PyUtf) $Leak --prose $bodyFile 2>&1 | Out-String
    $lrc = $LASTEXITCODE
    $num = git -C $Engine show --numstat --format= $h
    $mismatch = 0
    foreach ($line in ($num -split "`n")) {
        $f = ($line -split "`t"); if ($f.Count -lt 3) { continue }
        $fname = $f[2].Trim(); $add = $f[0]; $del = $f[1]
        if ($add -eq '-') { continue }
        if ($body -notmatch [regex]::Escape($fname) ) { $mismatch++; continue }
        $seg = ($body -split [regex]::Escape($fname))[1]
        if ($seg -notmatch "\(\+$add/-$del\)") { $mismatch++ }
    }
    $msg = Get-ChildItem -LiteralPath $Store -Filter ("msg-{0}.txt" -f $h.Substring(0, 7)) -ErrorAction SilentlyContinue
    if ($lrc -eq 0 -and $mismatch -eq 0 -and $msg) { Add-Verdict 'd5_showcase' 'OK' "коммит $($ru.Split(' ')[1]): leakcheck rc=0, numstat-пары совпали, msg-артефакт на месте" }
    else { Add-Verdict 'd5_showcase' 'ПРОВАЛ' "leakcheck rc=$lrc, расхождений numstat=$mismatch, msg-артефакт=$([bool]$msg)" }
}
foreach ($p in @(
    @{ r = $Engine; l = 'main';         remote = 'origin'; rb = 'main' },
    @{ r = $Kit;    l = 'kit-all-sync'; remote = 'fork';   rb = 'kit-all-sync' },
    @{ r = $Kit;    l = 'master';       remote = 'fork';   rb = 'master' })) {
    $ahead = git -C $p.r rev-list --count "$($p.remote)/$($p.rb)..$($p.l)" 2>$null
    if ($null -eq $ahead -or $ahead -eq '') { Add-Verdict "d5_push_$($p.rb)_$($p.l)" 'НЕТ ВХОДА' "нет ссылки $($p.remote)/$($p.rb)"; continue }
    if ([int]$ahead -eq 0) { Add-Verdict "d5_push_$($p.rb)_$($p.l)" 'OK' "$($p.remote)/$($p.rb) не отстаёт от $($p.l)" }
    else { Add-Verdict "d5_push_$($p.rb)_$($p.l)" 'ПРОВАЛ' "$($p.remote)/$($p.rb) отстаёт на $ahead — пуш не выполнен" }
}

Write-Host '=== ИТОГ ==='
$bad = @($results.Values | Where-Object { $_.state -eq 'ПРОВАЛ' }).Count
$miss = @($results.Values | Where-Object { $_.state -eq 'НЕТ ВХОДА' }).Count
Write-Host ("  ПРОВАЛОВ: {0}, НЕТ ВХОДА: {1}, OK: {2}" -f $bad, $miss, ($results.Count - $bad - $miss))
if ($bad -gt 0) { exit 1 }
if ($miss -gt 0) { exit 2 }
exit 0
