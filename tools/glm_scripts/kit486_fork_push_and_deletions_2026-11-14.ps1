#Requires -Version 7.0
<#
.SYNOPSIS
    Был ли пуш форка llama.cpp и чем объясняются -9874 строки в отличии от апстрима (задача #361).

.DESCRIPTION
    kit485 вскрыл дефект собственной меры: в llama-kit remote «origin» = апстрим ggml-org, а форк
    bahooo22 называется «fork», поэтому сравнение с origin/kit-all-sync не измерило ничего. Мерж
    чистый (0 конфликтных маркеров, патчи счётчика/upload-stream/moe-cache на месте), HEAD впереди
    апстрима на 24 коммита и позади на 3. Но diff --stat origin/master...HEAD = 73 файла,
    +452/-9874: удаления надо объяснить фактом, а не догадкой. Скрипт меряет:
      1 ссылки fork/* и ahead/behind HEAD против fork/kit-all-sync - ответ «был ли пуш»;
      2 какие коммиты не запушены в форк;
      3 топ файлов по удалениям и их каталоги - осознанное удаление workflow (#351) или потеря кода;
      4 отдельно удаления в коде движка (src, ggml, common, tools) - там потерь быть не должно.

    Коды возврата: 0 - снято; 2 - не состоялось (нет репозитория/git).
#>
[CmdletBinding()]
param(
    [string]$Repo = 'C:\Projects\Strata-3060Ti\llama-kit',
    [string]$WorkDir = 'E:\tmp\kit486',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit486-push-state.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit486-push-state.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit486-push-state.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Run-Git([string[]]$argv, [int]$timeoutMs = 180000) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'git'; $psi.ArgumentList.Add('-C'); $psi.ArgumentList.Add($Repo)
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
if (-not (Test-Path -LiteralPath (Join-Path $Repo '.git'))) { Say "ОТКАЗ: нет $Repo\.git"; Save-Log; exit 2 }

Say '=== шаг 1: ссылки форка и был ли пуш ==='
$br = (Run-Git @('rev-parse', '--abbrev-ref', 'HEAD')).Out
Say ("  ветка: {0}; HEAD: {1}" -f $br, (Run-Git @('rev-parse', '--short', 'HEAD')).Out)
foreach ($ref in @('fork/kit-all-sync', 'fork/kit-all', 'fork/master', 'fork/bench-3060ti', 'fork/h2d-hooks-head')) {
    $r = Run-Git @('rev-parse', '--short', $ref)
    if ($r.Rc -ne 0) { Say ("  {0,-24} НЕТ ссылки" -f $ref); continue }
    $ah = (Run-Git @('rev-list', '--count', "$ref..HEAD")).Out
    $be = (Run-Git @('rev-list', '--count', "HEAD..$ref")).Out
    $dt = (Run-Git @('log', '-1', '--format=%ad %s', '--date=short', $ref)).Out
    Say ("  {0,-24} = {1}; HEAD впереди {2}, позади {3}" -f $ref, $r.Out, $ah, $be)
    Say ("      последнее: {0}" -f $dt)
}
$up = Lines (Run-Git @('log', '--oneline', 'fork/kit-all-sync..HEAD')).Out
Say ("  НЕ запушено в fork/kit-all-sync: {0} коммитов" -f $up.Count)
foreach ($l in @($up | Select-Object -First 20)) { Say ("    | {0}" -f $l) }
$behind = Lines (Run-Git @('log', '--oneline', 'HEAD..fork/kit-all-sync')).Out
Say ("  в форке есть, а локально нет: {0} коммитов" -f $behind.Count)
foreach ($l in @($behind | Select-Object -First 10)) { Say ("    | {0}" -f $l) }

Say ''
Say '=== шаг 2: чем объясняются удаления против апстрима ==='
$ns = Lines (Run-Git @('diff', '--numstat', 'origin/master...HEAD')).Out
$rows = @()
foreach ($l in $ns) {
    $p = $l -split "`t"
    if ($p.Count -lt 3) { continue }
    $add = 0; $del = 0
    [void][int]::TryParse($p[0], [ref]$add); [void][int]::TryParse($p[1], [ref]$del)
    $rows += [pscustomobject]@{ Add = $add; Del = $del; Path = $p[2] }
}
$totAdd = ($rows | Measure-Object -Property Add -Sum).Sum
$totDel = ($rows | Measure-Object -Property Del -Sum).Sum
Say ("  файлов: {0}; всего +{1}/-{2}" -f $rows.Count, $totAdd, $totDel)
Say '  топ-15 по удалениям:'
foreach ($r in @($rows | Sort-Object Del -Descending | Select-Object -First 15)) {
    Say ("    -{0,-6} +{1,-5} {2}" -f $r.Del, $r.Add, $r.Path)
}
Say '  разбивка удалений по верхнему каталогу:'
$groups = @($rows | Group-Object { ($_.Path -split '/')[0] } | Sort-Object { ($_.Group | Measure-Object -Property Del -Sum).Sum } -Descending)
foreach ($g in $groups) {
    $d = ($g.Group | Measure-Object -Property Del -Sum).Sum
    $a = ($g.Group | Measure-Object -Property Add -Sum).Sum
    Say ("    {0,-22} файлов {1,3}  +{2,-6} -{3}" -f $g.Name, $g.Count, $a, $d)
}

Say ''
Say '=== шаг 3: удаления в коде движка (там потерь быть не должно) ==='
$code = @($rows | Where-Object { $_.Path -match '^(src|ggml|common|tools|include)/' })
$codeDel = ($code | Measure-Object -Property Del -Sum).Sum
$codeAdd = ($code | Measure-Object -Property Add -Sum).Sum
Say ("  файлов кода: {0}; +{1}/-{2}" -f $code.Count, $codeAdd, $codeDel)
foreach ($r in @($code | Sort-Object Del -Descending | Select-Object -First 12)) {
    Say ("    -{0,-6} +{1,-5} {2}" -f $r.Del, $r.Add, $r.Path)
}
$zero = @($code | Where-Object { $_.Add -eq 0 -and $_.Del -gt 0 })
Say ("  файлов кода ТОЛЬКО с удалениями (подозрение на потерю): {0}" -f $zero.Count)
foreach ($r in @($zero | Select-Object -First 10)) { Say ("    | -{0} {1}" -f $r.Del, $r.Path) }
Save-Log
exit 0
