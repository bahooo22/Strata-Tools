#Requires -Version 7.0
<#
.SYNOPSIS
    Смержен ли форк llama.cpp нормально и был ли пуш (вопрос пользователя, задача #361).

.DESCRIPTION
    kit483 снял: llama-kit HEAD 493b7973f (kit-all-sync, «синк догнал origin/master, 46 коммитов»),
    патчи форка на месте, git cherry kit-all-sync kit-all = 0. Вопрос пользователя - нормально ли
    смержен форк и не было ли пуша. Скрипт мерит, а не предполагает:
      1 remote-ы и fetch (обновляет только remote-tracking, рабочее дерево не трогает, пуша НЕТ);
      2 ahead/behind HEAD против origin/kit-all-sync - это и есть ответ «был ли пуш»;
      3 отношение к апстриму: содержит ли HEAD upstream/master, сколько коммитов форка сверху;
      4 следы плохого мержа: конфликтные маркеры в дереве, потерянные наши патчи (маркеры по
        содержимому), пустые/оборванные мерж-коммиты;
      5 то же для ветки kit-all и для Strata-дерева engine-kit-kitall (контроль полноты).

    Коды возврата: 0 - состояние снято; 2 - не состоялось (нет репозитория или git).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$WorkDir = 'E:\tmp\kit485',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit485-fork-state.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit485-fork-state.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit485-fork-state.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Run-Git([string]$repo, [string[]]$argv, [int]$timeoutMs = 120000) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'git'; $psi.ArgumentList.Add('-C'); $psi.ArgumentList.Add($repo)
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($timeoutMs)) { try { $p.Kill() } catch { }; return @{ Rc = -99; Out = ''; Err = 'таймаут' } }
    $p.WaitForExit()
    return @{ Rc = $p.ExitCode; Out = $oT.Result.Trim(); Err = $eT.Result.Trim() }
}
function Lines([string]$s) { return @($s -split "\r?\n" | Where-Object { $_ -ne '' }) }

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Say 'ОТКАЗ: нет git'; Save-Log; exit 2 }
$kit = Join-Path $Stand 'llama-kit'
if (-not (Test-Path -LiteralPath (Join-Path $kit '.git'))) { Say "ОТКАЗ: нет $kit\.git"; Save-Log; exit 2 }

Say '=== шаг 1: remote-ы и fetch (пуша НЕТ) ==='
$rem = Run-Git $kit @('remote', '-v')
foreach ($l in (Lines $rem.Out)) { Say ("  {0}" -f $l) }
$f = Run-Git $kit @('fetch', '--all', '--prune') 300000
Say ("  fetch rc={0}" -f $f.Rc)
foreach ($l in @(Lines ($f.Out + "`n" + $f.Err) | Select-Object -First 12)) { Say ("    | {0}" -f $l) }

Say ''
Say '=== шаг 2: был ли пуш (HEAD против origin) ==='
$br = (Run-Git $kit @('rev-parse', '--abbrev-ref', 'HEAD')).Out
Say ("  текущая ветка: {0}" -f $br)
$sb = Run-Git $kit @('status', '-sb')
foreach ($l in @(Lines $sb.Out | Select-Object -First 6)) { Say ("  {0}" -f $l) }
foreach ($ref in @('origin/kit-all-sync', 'origin/kit-all', 'origin/master', 'origin/bench-3060ti')) {
    $r = Run-Git $kit @('rev-parse', '--short', $ref)
    if ($r.Rc -ne 0) { Say ("  {0}: НЕТ такой ссылки" -f $ref); continue }
    $ahead = (Run-Git $kit @('rev-list', '--count', "$ref..HEAD")).Out
    $behind = (Run-Git $kit @('rev-list', '--count', "HEAD..$ref")).Out
    Say ("  {0,-24} = {1}; HEAD впереди на {2}, позади на {3}" -f $ref, $r.Out, $ahead, $behind)
}
$unpushed = Lines (Run-Git $kit @('log', '--oneline', 'origin/kit-all-sync..HEAD')).Out
Say ("  НЕ запушено в origin/kit-all-sync: {0} коммитов" -f $unpushed.Count)
foreach ($l in @($unpushed | Select-Object -First 15)) { Say ("    | {0}" -f $l) }
$dirty = Lines (Run-Git $kit @('status', '--porcelain')).Out
Say ("  грязных файлов в дереве: {0}" -f $dirty.Count)
foreach ($l in @($dirty | Select-Object -First 8)) { Say ("    | {0}" -f $l) }

Say ''
Say '=== шаг 3: отношение к апстриму ==='
foreach ($up in @('upstream/master', 'origin/master')) {
    $r = Run-Git $kit @('rev-parse', '--short', $up)
    if ($r.Rc -ne 0) { Say ("  {0}: НЕТ" -f $up); continue }
    $isAnc = Run-Git $kit @('merge-base', '--is-ancestor', $up, 'HEAD')
    $cnt = (Run-Git $kit @('rev-list', '--count', "$up..HEAD")).Out
    $beh = (Run-Git $kit @('rev-list', '--count', "HEAD..$up")).Out
    Say ("  {0,-18} = {1}; содержится в HEAD: {2}; коммитов форка сверху: {3}; HEAD отстаёт: {4}" -f `
        $up, $r.Out, $(if ($isAnc.Rc -eq 0) { 'ДА' } else { 'НЕТ' }), $cnt, $beh)
}
$mb = Run-Git $kit @('log', '-1', '--format=%h %ad %s', '--date=short', 'HEAD')
Say ("  HEAD: {0}" -f $mb.Out)
$merges = Lines (Run-Git $kit @('log', '--oneline', '--merges', '-6')).Out
Say ("  последних мерж-коммитов: {0}" -f $merges.Count)
foreach ($l in $merges) { Say ("    | {0}" -f $l) }

Say ''
Say '=== шаг 4: следы плохого мержа ==='
$conf = @(Get-ChildItem -LiteralPath $kit -Recurse -File -Include '*.cu', '*.cuh', '*.cpp', '*.h', '*.txt', '*.md' -ErrorAction SilentlyContinue |
          Where-Object { $_.FullName -notmatch '\\build|\\\.git\\' } |
          Select-String -Pattern '^<<<<<<< |^>>>>>>> ' -List -ErrorAction SilentlyContinue)
Say ("  файлов с конфликтными маркерами: {0}" -f $conf.Count)
foreach ($h in @($conf | Select-Object -First 6)) { Say ("    | {0}:{1}" -f $h.Path, $h.LineNumber) }
$marks = @(
    @{ n = 'счётчик графа'; p = 'GGML_CUDA_GRAPH_NODES' },
    @{ n = 'upload-stream'; p = 'GGML_CUDA_UPLOAD_STREAM' },
    @{ n = 'moe-cache'; p = 'llama-moe-cache\.h' }
)
$roots = @('ggml\src\ggml-cuda', 'src', 'common') | ForEach-Object { Join-Path $kit $_ } |
         Where-Object { Test-Path -LiteralPath $_ -PathType Container }
$files = @(foreach ($r in $roots) { Get-ChildItem -LiteralPath $r -Recurse -File -Include '*.cu', '*.cuh', '*.cpp', '*.h' -ErrorAction SilentlyContinue })
foreach ($m in $marks) {
    $hits = @($files | Select-String -Pattern $m.p -List -ErrorAction SilentlyContinue)
    Say ("  патч «{0}» в HEAD: файлов {1} {2}" -f $m.n, $hits.Count, $(if ($hits.Count) { '(на месте)' } else { '(ПОТЕРЯН)' }))
}
$st = Run-Git $kit @('diff', '--stat', 'origin/master...HEAD')
$stl = Lines $st.Out
Say ("  отличие форка от origin/master: {0} строк diff --stat" -f $stl.Count)
foreach ($l in @($stl | Select-Object -Last 6)) { Say ("    | {0}" -f $l) }

Say ''
Say '=== шаг 5: контроль соседних деревьев ==='
foreach ($t in @('llama.cpp', 'engine-kit-kitall', 'engine')) {
    $d = Join-Path $Stand $t
    if (-not (Test-Path -LiteralPath (Join-Path $d '.git'))) { Say ("  {0}: нет .git" -f $t); continue }
    $b = (Run-Git $d @('rev-parse', '--abbrev-ref', 'HEAD')).Out
    $h = (Run-Git $d @('rev-parse', '--short', 'HEAD')).Out
    $s = Lines (Run-Git $d @('status', '-sb')).Out
    Say ("  {0}: ветка={1} HEAD={2}" -f $t, $b, $h)
    foreach ($l in @($s | Select-Object -First 1)) { Say ("      {0}" -f $l) }
    $up = Run-Git $d @('rev-list', '--count', "origin/$b..HEAD")
    if ($up.Rc -eq 0) { Say ("      не запушено в origin/{0}: {1} коммитов" -f $b, $up.Out) }
}
Save-Log
exit 0
