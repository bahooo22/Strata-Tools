# Что именно из «обновления» кормит собранные бинарники, и стоит ли перелиновывать kit.
#
# Основание. Предполёт sync3_offline_preflight_2026-11-17.ps1 (rc=0, 01:20) показал:
#   - сборка комплекта идёт из llama-kit (ветка kit-all-sync, HEAD c5645b4a6) + ggml-пин llama-3cf
#     (3cf03257f) + engine; llama-master в входах сборки НЕ участвует;
#   - дельта 4303cd94a..origin/master = 34 файла: 23 из них mtmd (vision), 2 opencl,
#     1 grammar, 1 gguf-py, остальные examples/tools/tests;
#   - kit-all-sync против origin/master: 50 своих / 25 позади.
# Отсюда вопрос, на который отвечает этот носитель: если смержить 5 коммитов только в master,
# меняется ли ХОТЬ ОДИН байт в собираемых llama-server.exe / strata-*.exe. Если нет - «обновить
# бинарники» требует отдельного решения: перелиновать kit-all-sync на новый master, а это 25+5
# чужих коммитов в патчную ветку, и надо заранее знать, линяет ли она чисто.
#
# Ничего не пишет в refs и дерево: git-чтение + merge-tree --write-tree (пишет только объекты,
# головы не двигает) + чтение CMakeCache и bin-каталога прошлого цикла.
# Запуск: powershell -File sync3_kit_vs_master_2026-11-17.ps1
# Коды: 0 - ответ снят; 2 - git или вход сборки недоступны.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Root = 'C:\Projects\Strata-3060Ti'
$KIT = "$Root\llama-kit"
$UP = 'refs/remotes/origin/master'
$BASE = '4303cd94a'
$Pin = '3cf03257f'

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}

Write-Host ("часы: {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Date))

Write-Host ''
Write-Host '=== A. как kit-all-sync связан с master исторически ==='
$mb = (G $KIT @('merge-base', $UP, 'kit-all-sync')).Text
Write-Host ("  merge-base(upstream master, kit-all-sync) = {0}" -f $mb)
Write-Host ("  этим же merge-base является база прошлого синка {0}? {1}" -f $BASE,
    $(if ((G $KIT @('merge-base', '--is-ancestor', $BASE, 'kit-all-sync')).Rc -eq 0) { 'да' } else { 'НЕТ' }))
$mrg = @(G $KIT @('log', '--oneline', '--no-decorate', '--merges', '-8', 'kit-all-sync')).Lines |
    Where-Object { $_ }
Write-Host ("  последние мерж-коммиты в kit-all-sync ({0}):" -f $mrg.Count)
foreach ($l in $mrg) { Write-Host ("    {0}" -f $l) }
$cnt = (G $KIT @('rev-list', '--left-right', '--count', ("kit-all-sync..." + $UP))).Text
Write-Host ("  kit vs origin/master (своих/позади): {0}" -f $cnt)

Write-Host ''
Write-Host '=== B. дельта 4303cd94a..origin/master: что из неё есть в дереве kit и отличается ли ==='
$dm = G $KIT @('diff', '--name-only', ($BASE + '..' + $UP))
if ($dm.Rc -ne 0) { Write-Host ("  git diff не состоялся (rc={0})" -f $dm.Rc); exit 2 }
$files = @($dm.Lines | Where-Object { $_ })
Write-Host ("  файлов: {0}" -f $files.Count)
$same = 0; $diff = 0; $absent = 0
$rows = New-Object System.Collections.Generic.List[string]
foreach ($f in $files) {
    $hm = (G $KIT @('rev-parse', ($UP + ':' + $f))).Text.Trim()
    $hk = (G $KIT @('rev-parse', ('kit-all-sync:' + $f))).Text.Trim()
    if ($hk -eq '' -or $hk -match 'fatal') { $absent++; $rows.Add(("    ОТСУТСТВУЕТ в kit : {0}" -f $f)); continue }
    if ($hm -eq $hk) { $same++ }
    else { $diff++; $rows.Add(("    РАЗЛИЧАЕТСЯ       : {0}" -f $f)) }
}
Write-Host ("  идентичен в master и kit: {0}; различается: {1}; нет в kit: {2}" -f $same, $diff, $absent)
foreach ($r in $rows) { Write-Host $r }

Write-Host ''
Write-Host '=== C. компилирует ли вообще наш билд эти пути (CMakeCache прошлого цикла) ==='
$Cache = [ordered]@{
    'llama (sync1636-build-llama)' = 'F:\tmp\sync1636-build-llama\CMakeCache.txt'
    'strata (sync1636-build-strata)' = 'F:\tmp\sync1636-build-strata\CMakeCache.txt'
}
foreach ($k in $Cache.Keys) {
    $p = $Cache[$k]
    if (-not (Test-Path -LiteralPath $p)) { Write-Host ("  {0} : кэша нет {1}" -f $k, $p); continue }
    $t = @(Get-Content -LiteralPath $p -ErrorAction SilentlyContinue)
    $pick = @('GGML_OPENCL', 'GGML_CUDA', 'LLAMA_BUILD_MTMD', 'BUILD_SHARED_LIBS', 'CMAKE_HOME_DIRECTORY',
              'LLAMA_CURL', 'GGML_NATIVE', 'STRATA_MMQ')
    Write-Host ("  {0}:" -f $k)
    foreach ($key in $pick) {
        $hit = @($t | Where-Object { $_ -match ('^' + $key + ':') })
        if ($hit.Count -gt 0) { Write-Host ("      {0}" -f $hit[0]) }
    }
}
Write-Host '  что лежит в bin прошлого цикла (крупные артефакты):'
foreach ($d in @('F:\tmp\sync1636-build-llama\bin', 'F:\tmp\sync1636-build-strata')) {
    if (-not (Test-Path -LiteralPath $d)) { Write-Host ("    {0} : каталога нет" -f $d); continue }
    $fl = @(Get-ChildItem -LiteralPath $d -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Length -gt 5MB -and ($_.Extension -in '.exe', '.dll') } |
        Sort-Object -Property LastWriteTime -Descending)
    foreach ($x in ($fl | Select-Object -First 12)) {
        Write-Host ("      {0,-28} {1,10:N0} Б  {2:MM-dd HH:mm}" -f $x.Name, $x.Length, $x.LastWriteTime)
    }
    $mtmd = @($fl | Where-Object { $_.Name -match 'mtmd' })
    Write-Host ("      файлов >5MiB с 'mtmd' в имени: {0}" -f $mtmd.Count)
}

Write-Host ''
Write-Host '=== D. проба перелиновки kit-all-sync на origin/master (merge-tree, головы не трогает) ==='
$mt = G $KIT @('merge-tree', '--write-tree', '--name-only', 'kit-all-sync', $UP)
Write-Host ("  rc={0} (0 = линяет без конфликтов)" -f $mt.Rc)
$mtLines = @($mt.Lines | Where-Object { $_ })
if ($mt.Rc -eq 0) {
    Write-Host ("  дерево: {0}; изменённых файлов в пробе: {1}" -f $mtLines[0], [Math]::Max(0, $mtLines.Count - 1))
    foreach ($l in ($mtLines | Select-Object -Skip 1 -First 15)) { Write-Host ("      {0}" -f $l) }
} else {
    Write-Host '  КОНФЛИКТЫ:'
    foreach ($l in $mtLines) { Write-Host ("      {0}" -f $l) }
}
Write-Host ''
Write-Host ("  для сравнения: та же проба против пина ggml {0}, rc={1}" -f $Pin,
    (G $KIT @('merge-tree', '--write-tree', '3cf03257f', $UP)).Rc)

Write-Host ''
Write-Host '=== E. что меняет апстрим в бинарном контракте движка ==='
foreach ($spec in @(
        @{ t = 'src/llama-grammar.cpp (есть в дельте) - дифф master..kit'; a = @('diff', '--stat', ('{0}..{1} -- src/llama-grammar.cpp' -f 'kit-all-sync', $UP)) },
        @{ t = 'tools/server/server-context.cpp - дифф master..kit'; a = @('diff', '--stat', ('{0}..{1} -- tools/server/server-context.cpp' -f 'kit-all-sync', $UP)) },
        @{ t = '5 коммитов: трогают ли они ggml/src/ggml-cuda (наш CUDA-путь)'; a = @('diff', '--name-only', ('{0}..{1} -- ggml/src/ggml-cuda' -f $BASE, $UP)) })) {
    $r = G $KIT $spec.a
    $n = @(G $KIT $spec.a).Lines | Where-Object { $_ }
    Write-Host ("  {0}: строк вывода {1}" -f $spec.t, $n.Count)
    foreach ($l in ($n | Select-Object -First 4)) { Write-Host ("      {0}" -f $l) }
}

Write-Host ''
Write-Host 'ИТОГ: ни одна голова, ни одно дерево, ни один прогон не изменены'
exit 0
