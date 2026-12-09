# Офлайн-предполёт цепочки «обновить -> собрать -> проверить -> закрепить бинарники -> пуш».
#
# Назначение: пока стенд занят прогонами (указание 17.11 01:0x «тогда жди окончания прогонов»),
# выяснить БЕЗ касания дерева и без GPU, что именно нужно обновлять. Ключевой вопрос, на который
# отвечает носитель: сборка комплекта идёт из llama-kit и ggml-пина llama-3cf (параметры
# sync1636_step2_build_2026-11-16.ps1), а апстримные 5 коммитов пришли в master worktree
# llama-master. Если эти пять не входят в голову llama-kit и не трогают CUDA/ggml-путь, то
# «обновить бинарники серверов» означает НЕ то же самое, что «смержить master».
#
# Ничего не пишет, не коммитит, не собирает. Только git-чтение, Test-Path и замеры дисков.
# Запуск: powershell -File sync3_offline_preflight_2026-11-17.ps1
# Коды: 0 - предполёт снят; 2 - не состоялся (git или путь недоступны).

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Root = 'C:\Projects\Strata-3060Ti'
$Wt = [ordered]@{
    'llama-master' = "$Root\llama-master"
    'llama-kit'    = "$Root\llama-kit"
    'llama-3cf'    = "$Root\llama-3cf"
    'engine'       = "$Root\engine"
}
$S = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'
$SESS = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
$BaseIn = '4303cd94a'      # фактически влитая база прошлого синка
$TipUp = 'refs/remotes/origin/master'

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}

Write-Host ("часы: {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Date))

Write-Host ''
Write-Host '=== 1. топология куста: на каких ветках живут worktree сборки ==='
foreach ($k in $Wt.Keys) {
    $d = $Wt[$k]
    if (-not (Test-Path -LiteralPath $d)) { Write-Host "  $k : КАТАЛОГА НЕТ"; continue }
    $br = (G $d @('rev-parse', '--abbrev-ref', 'HEAD')).Text
    $hd = (G $d @('rev-parse', '--short', 'HEAD')).Text
    $dirty = @( (G $d @('status', '--porcelain')).Lines | Where-Object { $_ } ).Count
    $ups = (G $d @('rev-parse', '--abbrev-ref', '@{upstream}')).Text
    Write-Host ("  {0,-13} ветка {1,-22} HEAD {2}  грязных {3}  upstream {4}" -f $k, $br, $hd, $dirty, $ups)
}
Write-Host '  общие refs? (один .git на куст):'
foreach ($k in 'llama-master', 'llama-kit') {
    $gd = (G $Wt[$k] @('rev-parse', '--git-common-dir')).Text
    Write-Host ("    {0,-13} -> {1}" -f $k, $gd)
}

Write-Host ''
Write-Host '=== 2. входят ли 5 апстримных коммитов в голову llama-kit и в пин ggml ==='
foreach ($k in 'llama-master', 'llama-kit', 'llama-3cf') {
    $d = $Wt[$k]
    if (-not (Test-Path -LiteralPath $d)) { continue }
    $anc = (G $d @('merge-base', '--is-ancestor', $BaseIn, 'HEAD')).Rc
    $cnt = (G $d @('rev-list', '--left-right', '--count', "HEAD...$TipUp")).Text
    Write-Host ("  {0,-13} база прошлого синка предок HEAD: {1} (0 = да); HEAD vs origin/master (мы/апстрим): {2}" -f
        $k, $(if ($anc -eq 0) { 'да' } else { 'НЕТ' }), $cnt)
}

Write-Host ''
Write-Host '=== 3. дельта base..origin/master по файлам и её класс ==='
$dm = G $Wt['llama-master'] @('diff', '--name-only', "$BaseIn..$TipUp")
if ($dm.Rc -ne 0) { Write-Host "  git diff не состоялся (rc=$($dm.Rc)): $((@($dm.Lines)[0]))"; exit 2 }
$files = @($dm.Lines | Where-Object { $_ })
Write-Host ("  файлов в дельте: {0}" -f $files.Count)
$cls = [ordered]@{
    'ggml-cuda (кормит сборку CUDA)' = '^ggml/src/ggml-cuda/'
    'ggml-opencl (не в нашем билде)' = '^ggml/src/ggml-opencl/'
    'ggml-core/common'               = '^ggml/src/ggml-(core|base|backend|muf|sfile)'
    'src/ (движок llama)'            = '^src/'
    'include/ (публичные заголовки)' = '^include/'
    'mtmd (vision)'                  = '^include/mtmd\.h$|^tools/mtmd|^examples/mtmd'
    'convert/python'                 = '^convert\.py$|^gguf-py/|^tools/(convert|replace)'
    'chat templates/parser'          = '^tests/templates/|^src/chat'
    'examples/tools/tests'           = '^examples/|^tests/|^tools/'
}
$assigned = @{}
foreach ($f in $files) {
    foreach ($c in $cls.Keys) {
        if ($f -match $cls[$c]) {
            if (-not $assigned.Contains($c)) { $assigned[$c] = New-Object System.Collections.Generic.List[string] }
            $assigned[$c].Add($f); break
        }
    }
}
foreach ($c in $cls.Keys) {
    if (-not $assigned.Contains($c)) { continue }
    Write-Host ("  {0}: {1}" -f $c, $assigned[$c].Count)
    foreach ($f in $assigned[$c]) { Write-Host "      $f" }
}
Write-Host ''
Write-Host '  что говорят сами 5 коммитов (файлы по коммитам):'
foreach ($l in (G $Wt['llama-master'] @('log', '--oneline', '--no-decorate', "$BaseIn..$TipUp")).Lines) {
    if (-not $l) { continue }
    $h = ($l -split '\s+')[0]
    $nf = @(G $Wt['llama-master'] @('show', '--name-only', '--format=', $h)).Lines | Where-Object { $_ }
    Write-Host ("    {0}  файлов {1}: {2}" -f $l.Substring(0, [Math]::Min(90, $l.Length)), $nf.Count, (($nf | Select-Object -First 4) -join ' '))
}

Write-Host ''
Write-Host '=== 4. входы сборки комплекта (параметры прошлого цикла) ==='
$Need = [ordered]@{
    'engine (Strata)'      = "$Root\engine"
    'llama-kit'            = "$Root\llama-kit"
    'llama-3cf (ggml пин)' = "$Root\llama-3cf"
    'CUDA'                 = 'F:\CUDA\cuda-13.3'
    'CUDA bin (cuobjdump)' = 'F:\CUDA\cuda-13.3-kit\bin'
    'VS 18'                = 'f:\Program Files\Microsoft Visual Studio\18\Professional'
}
foreach ($k in $Need.Keys) { Write-Host ("  {0,-20} {1,-42} {2}" -f $k, $Need[$k], $(if (Test-Path -LiteralPath $Need[$k]) { 'есть' } else { 'НЕТ' })) }
foreach ($k in 'llama-kit', 'llama-3cf', 'engine') {
    $d = $Wt[$k]
    $hd = (G $d @('rev-parse', '--short', 'HEAD')).Text
    Write-Host ("  {0,-12} HEAD {1} (прошлый цикл ждал: llama-kit c5645b4a6, llama-3cf 3cf03257f, engine с мержем 74da7cf82)" -f $k, $hd)
}
foreach ($t in '74da7cf82') {
    $anc = (G $Wt['engine'] @('merge-base', '--is-ancestor', $t, 'HEAD')).Rc
    Write-Host ("  engine содержит плановый мерж {0}: {1}" -f $t, $(if ($anc -eq 0) { 'да' } else { 'НЕТ' }))
}

Write-Host ''
Write-Host '=== 5. куда собирать и что занято живым прогоном ==='
foreach ($d in @(Get-ChildItem -LiteralPath 'F:\tmp' -Directory -Filter 'sync*-build-*' -ErrorAction SilentlyContinue)) {
    $n = @(Get-ChildItem -LiteralPath $d.FullName -Recurse -File -ErrorAction SilentlyContinue |
           Where-Object { $_.Length -gt 1MB }).Count
    Write-Host ("  {0,-32} крупных файлов {1}; трогать нельзя, если на него смотрит живой движок" -f $d.Name, $n)
}
Write-Host ("  F: свободно {0:N1} ГиБ (комплект прошлого цикла ~30 ГиБ)" -f ((Get-PSDrive F).Free / 1GB))
Write-Host ("  C: свободно {0:N1} ГиБ" -f ((Get-PSDrive C).Free / 1GB))
$bdf = 'E:\tmp\grid16\build-dir.txt'
if (Test-Path -LiteralPath $bdf) {
    Write-Host ("  носитель пути сборки (build-dir.txt): {0}" -f ((Get-Content -LiteralPath $bdf -Raw -Encoding UTF8) -replace '\s+', ' '))
}

Write-Host ''
Write-Host '=== 6. готовы ли носители цепочки ==='
$Carriers = [ordered]@{
    'мерж+пуш второго синка'   = "$S\sync2_push_2026-11-16_2339.ps1"
    'сборка полным ходом'      = "$S\sync1636_step2_build_2026-11-16.ps1"
    'носитель сборки kit502'   = "$S\kit502_local_full_build_2026-11-14.ps1"
    'приёмка после сборки'     = "$S\kit497_postbuild_accept_2026-11-14.ps1"
    'переключатель пути сборки' = "$S\set_build_dir_2026-11-16.py"
    'гейт путей harness'       = "$S\harness_paths_gate_2026-11-16.py"
    'сторóж слива прогонов'    = "$S\wait_captures_drain_2026-11-17.ps1"
    'снятие зависшего сторожа' = "$S\stop_stuck_guard_2026-11-17.ps1"
}
foreach ($k in $Carriers.Keys) {
    Write-Host ("  {0,-26} {1}" -f $k, $(if (Test-Path -LiteralPath $Carriers[$k]) { 'есть' } else { 'НЕТ ' + $Carriers[$k] }))
}
$GitDir = "$Root\llama.cpp\.git\worktrees\llama-master"
$body = "$GitDir/MSG_master_sync2_5commits_2026-11-16"
Write-Host ("  файл тела коммита синка: {0}" -f $(if (Test-Path -LiteralPath $body) { 'есть (цифры numstat в нём надо переснять после мержа)' } else { 'НЕТ - тело пишется по numstat staged-мержа' }))
Write-Host ("  MSG_* в этом .git сейчас: {0}" -f @(Get-ChildItem -LiteralPath $GitDir -Filter 'MSG_*' -File -ErrorAction SilentlyContinue).Count)
Write-Host ''
Write-Host 'ИТОГ: предполёт снят, ни один файл не изменён'
exit 0
