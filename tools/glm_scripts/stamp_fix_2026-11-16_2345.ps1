# Починка ошибочных меток времени в именах носителей и в ссылках на них.
#
# Что за дефект: имена девятерых носителей этого вечера и одного артефакта я проставила «на глаз»
# (2355, 2358, 2359, 0015, 0025, 0045, 0055, 0105, 0110 и push-fixmoe-updates-2026-11-17.md),
# тогда как фактическая метка файла у них 23:18…23:40, а артефакт датирован 17.11, которого ещё нет.
# Мера — метка времени файловой системы (Rename-Item её сохраняет), а не моя оценка.
#
# Запуск: pwsh -NoProfile -File stamp_fix_2026-11-16_2345.ps1 [-Apply]
# Без -Apply только печатает план. Коды: 0 = план/переименование и ссылки сошлись; 1 = ссылка
# осталась незакрытой; 2 = файл плана не найден.

param([switch]$Apply)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$Scr = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$Ses = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$MemP = 'C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock\memory'
$MemU = 'C:\Users\eXample\.qoder\memory'

# старое имя -> новое (минуты взяты из stat этих же файлов перед правкой)
$plan = New-Object System.Collections.Generic.List[string]
$plan.Add("$Scr\push_state_scan_2026-11-16_2355.ps1|push_state_scan_2026-11-16_2318.ps1")
$plan.Add("$Scr\push_and_updates_2026-11-16_2358.ps1|push_and_updates_2026-11-16_2319.ps1")
$plan.Add("$Scr\acceptance_fix_2026-11-16_2359.ps1|acceptance_fix_2026-11-16_2321.ps1")
$plan.Add("$Scr\prepush_state_2026-11-16_0015.ps1|prepush_state_2026-11-16_2325.ps1")
$plan.Add("$Scr\unpushed_and_overlap_2026-11-16_0025.ps1|unpushed_and_overlap_2026-11-16_2326.ps1")
$plan.Add("$Scr\push_fixmoe_2026-11-16_0045.ps1|push_fixmoe_2026-11-16_2331.ps1")
$plan.Add("$Scr\push_and_updates2_2026-11-16_0055.ps1|push_and_updates2_2026-11-16_2337.ps1")
$plan.Add("$Scr\sync2_push_2026-11-16_0105.ps1|sync2_push_2026-11-16_2339.ps1")
$plan.Add("$Scr\check_carrier_2026-11-16_0110.ps1|check_carrier_2026-11-16_2339.ps1")
$plan.Add("$Ses\push-fixmoe-updates-2026-11-17.md|push-fixmoe-updates-2026-11-16.md")
$plan.Add("E:\tmp\push_upd2_0115.out|push_upd2_2337.out")
$ren = [ordered]@{}
foreach ($row in $plan) { $p = $row -split '\|'; $ren[$p[0]] = $p[1] }
# строковые правки текста (по всем файлам перечня ниже); носитель меры исключён
$fix = New-Object System.Collections.Generic.List[object]
$fix.Add(@('push_state_scan_2026-11-16_2355.ps1', 'push_state_scan_2026-11-16_2318.ps1'))
$fix.Add(@('push_and_updates_2026-11-16_2358.ps1', 'push_and_updates_2026-11-16_2319.ps1'))
$fix.Add(@('acceptance_fix_2026-11-16_2359.ps1', 'acceptance_fix_2026-11-16_2321.ps1'))
$fix.Add(@('prepush_state_2026-11-16_0015.ps1', 'prepush_state_2026-11-16_2325.ps1'))
$fix.Add(@('unpushed_and_overlap_2026-11-16_0025.ps1', 'unpushed_and_overlap_2026-11-16_2326.ps1'))
$fix.Add(@('push_fixmoe_2026-11-16_0045.ps1', 'push_fixmoe_2026-11-16_2331.ps1'))
$fix.Add(@('push_and_updates2_2026-11-16_0055.ps1', 'push_and_updates2_2026-11-16_2337.ps1'))
$fix.Add(@('sync2_push_2026-11-16_0105.ps1', 'sync2_push_2026-11-16_2339.ps1'))
$fix.Add(@('check_carrier_2026-11-16_0110.ps1', 'check_carrier_2026-11-16_2339.ps1'))
$fix.Add(@('push-fixmoe-updates-2026-11-17.md', 'push-fixmoe-updates-2026-11-16.md'))
$fix.Add(@('E:/tmp/push_upd2_0115.out', 'E:/tmp/push_upd2_2337.out'))
$fix.Add(@('(17.11, 00:15–01:20, стенд занят прогонами)', '(16.11, 23:15–23:41, стенд занят прогонами)'))
$fix.Add(@('`content_unpushed_2026-11-16_0035.ps1`', '`unpushed_and_overlap_2026-11-16_2326.ps1`'))
$fix.Add(@('Инвентарь (носители `push_state_scan_2026-11-16_2318.ps1`, `unpushed_and_overlap_2026-11-16_2326.ps1`)',
    'Инвентарь (носители `push_state_scan_2026-11-16_2318.ps1` и `unpushed_and_overlap_2026-11-16_2326.ps1` — второй воспроизводит меру удалённого `content_unpushed_…`))'))
$fix.Add(@('**Обновление 17.11 (пуш незакрытой работы + проверка обновлений, стенд занят прогонами):**',
    '**Обновление 16.11, 23:15–23:41 (пуш незакрытой работы + проверка обновлений, стенд занят прогонами):**'))
$fix.Add(@('замена рабочих серверов, закрыт 23:5x)', 'замена рабочих серверов, закрыт 22:56–23:04)'))
$fix.Add(@('17.11: `fix-moe-cache-tune-room`', '16.11 23:3x: `fix-moe-cache-tune-room`'))
$fix.Add(@('(16–17.11.2026, форк llama)', '(16.11.2026, форк llama)'))
$fix.Add(@('здоровых файлах (17.11.2026)', 'здоровых файлах (16.11.2026)'))
$fix.Add(@('Носитель приготовлен и НЕ запускался:',
    'Носитель приготовлен и НЕ запускался (имя переснято по метке файла — было проставлено время, которого ещё не было):'))

# Цели собираются ПОСЛЕ переименования (иначе старые пути из снимка до правки исчезнут, и ссылки
# не перезапишутся). Сам этот носитель исключён: его тело содержит старые имена как шаблоны замены,
# и перепись превратила бы меру в самопарализацию.
Write-Host "=== 1. план переименования (мера — метка файловой системы) ==="
$missing = 0
foreach ($k in $ren.Keys) {
    if (-not (Test-Path -LiteralPath $k)) { Write-Host "  НЕТ ФАЙЛА: $k"; $missing++; continue }
    $st = (Get-Item -LiteralPath $k)
    $same = ($st.Name -eq $ren[$k])
    Write-Host ("  {0}  (mtime {1:HH:mm:ss}) -> {2}{3}" -f $st.Name, $st.LastWriteTime, $ren[$k],
        $(if ($same) { '  [уже как надо]' } else { '' }))
    if ($same -or -not $Apply) { continue }
    if ($k -match '\.out$') {
        Move-Item -LiteralPath $k -Destination (Join-Path (Split-Path -Parent $k) $ren[$k]) -Force
    } else {
        Rename-Item -LiteralPath $k -NewName $ren[$k]
    }
    Write-Host ("    переименовано")
}
if ($missing -gt 0 -and $Apply) { Write-Host "  пропущено файлов: $missing" }

# Цели собираются ПОСЛЕ переименования (иначе старые пути из снимка до правки исчезнут, и ссылки
# не перезапишутся). Сам этот носитель исключён: его тело содержит старые имена как шаблоны замены,
# и перепись превратила бы меру в самопарализацию.
$targets = @()
foreach ($k in $ren.Keys) {
    $dir = Split-Path -Parent $k
    $targets += @(Get-ChildItem -LiteralPath $dir -File |
        Where-Object { $_.Extension -in '.ps1', '.md' } | ForEach-Object { $_.FullName })
}
$targets = @(@($targets | Select-Object -Unique) + @(
    "$MemP\strata-upstreams-state.md", "$MemP\MEMORY.md", "$MemU\feedback-verify-dont-assume.md") |
    Where-Object { $_ -ne $PSCommandPath } | Select-Object -Unique)

Write-Host ''
Write-Host '=== 1.5 контроль таблицы замен ==='
# Реальный дефект этого носителя: элемент массива, собранный склейкой двух литералов через `+`
# на новой строке внутри @(...), свернулся в ДВА элемента, и пара тихо потеряла хвост замены
# (в отчёте осталась незакрытая скобка). Мера обязана это ловить до правки файлов.
$bad = 0
foreach ($pair in $fix) {
    if (@($pair).Count -ne 2) { Write-Host ("  ПАРА НЕВЕРНОЙ ФОРМЫ ({0} элементов): {1}" -f @($pair).Count, @($pair)[0]); $bad++ }
    foreach ($s in $pair) { if ($s -match "`n") { Write-Host '  замена содержит перевод строки'; $bad++ } }
}
$nohit = 0
foreach ($pair in $fix) {
    $found = $false
    foreach ($t in $targets) {
        if (-not (Test-Path -LiteralPath $t)) { continue }
        if ([System.IO.File]::ReadAllText($t).Contains($pair[0])) { $found = $true; break }
    }
    if (-not $found) { $nohit++; Write-Host ("  ни в одном файле не встречается: {0}" -f $pair[0]) }
}
if ($bad -gt 0) { Write-Host ("ИТОГ: таблица замен испорчена ({0}), файлы не правятся" -f $bad); exit 2 }
# У List[object] с массивами-элементами обёртка @(...) бросает OperationStopped
# «Argument types do not match»; размер снимается через .Count напрямую.
Write-Host ("  пар: {0}; без срабатывания (после применённой починки — норма): {1}" -f $fix.Count, $nohit)

Write-Host ''
Write-Host '=== 2. перепись ссылок и текстовых датировок ==='
$changed = 0
foreach ($t in ($targets | Sort-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $t)) { continue }
    $bytes = [System.IO.File]::ReadAllBytes($t)
    $bom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
    $text = [System.IO.File]::ReadAllText($t)
    $hits = 0
    foreach ($pair in $fix) {
        if ($pair[0] -eq $pair[1]) { continue }
        $n = ([regex]::Matches($text, [regex]::Escape($pair[0]))).Count
        if ($n -eq 0) { continue }
        $hits += $n
        if ($Apply) { $text = $text.Replace($pair[0], $pair[1]) }
        Write-Host ("  {0}: «{1}» -> «{2}» ({3}x)" -f (Split-Path -Leaf $t), $pair[0], $pair[1], $n)
    }
    if ($hits -eq 0) { continue }
    $changed++
    if (-not $Apply) { continue }
    $enc = New-Object System.Text.UTF8Encoding($bom)
    [System.IO.File]::WriteAllText($t, $text, $enc)
}
Write-Host ("  файлов затронуто: {0}" -f $changed)

Write-Host ''
Write-Host '=== 3. контроль: старых имён и фальшивых датировок не осталось ==='
$old = @()
foreach ($t in ($targets | Sort-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $t)) { continue }
    $text = [System.IO.File]::ReadAllText($t)
    foreach ($pair in $fix) {
        if ($pair[0] -eq $pair[1]) { continue }
        if ($text.Contains($pair[0])) { $old += ("{0}: {1}" -f (Split-Path -Leaf $t), $pair[0]) }
    }
}
foreach ($k in $ren.Keys) {
    $np = Join-Path (Split-Path -Parent $k) $ren[$k]
    if ((Test-Path -LiteralPath $k) -and $Apply) { $old += ("старое имя всё ещё на диске: " + $k) }
    if ($Apply -and -not (Test-Path -LiteralPath $np)) { $old += ("новое имя не появилось: " + $np) }
}
if (@($old).Count -gt 0) {
    if (-not $Apply) {
        Write-Host ("  в dry-режиме это список предстоящих замен: {0} позиций" -f @($old).Count)
        foreach ($o in $old) { Write-Host "    $o" }
    } else {
        Write-Host ("  ОСТАТКИ ({0}):" -f @($old).Count)
        foreach ($o in $old) { Write-Host "    $o" }
        Write-Host 'ИТОГ: ссылки закрыты не все'; exit 1
    }
}
if (-not $Apply) { Write-Host 'ИТОГ: план построен, правок не было (запусти с -Apply)'; exit 0 }
Write-Host 'ИТОГ: имена пересняты по метке файловой системы, ссылки закрыты'
exit 0
