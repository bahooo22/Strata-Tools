#Requires -Version 7.0
<#
.SYNOPSIS
    Покрытие патчей форка в ветках llama и выбор дерева для пересборки комплекта (задача #361).

.DESCRIPTION
    kit481/482 сняли: комплект собран из llama-kit (kit-all-sync, HEAD 493b7973f, arch 86;89;120),
    наш счётчик GGML_CUDA_GRAPH_NODES в дереве есть (src/llama-context.cpp:3146), а n_copies в
    ggml-vulkan/ggml-hexagon - апстримный, не наш патч. Просьба пользователя - собрать llama в
    portable с его патчем, поэтому надо мерить, какие патчи в какой ветке, а не угадывать:
      1 git cherry между kit-all и kit-all-sync (patch-id, не ancestor) - что не доехало;
      2 маркеры наших патчей по содержимому с фактическими строками (upload-stream, n_copies
        планировщика, moe-cache, h2d) в трёх деревьях;
      3 коммиты патчей по git log --all --grep;
      4 чем CI подаёт -LlamaSrc (из kit-build.yml), чтобы сборка шла тем же входом.

    Коды возврата: 0 - разведка снята; 2 - не состоялась (нет llama-kit/.git).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$WorkDir = 'E:\tmp\kit483',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit483-coverage.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit483-coverage.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit483-coverage.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Run-Git([string]$repo, [string[]]$argv) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'git'; $psi.ArgumentList.Add('-C'); $psi.ArgumentList.Add($repo)
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit(120000)) { try { $p.Kill() } catch { }; return '' }
    $p.WaitForExit()
    return ($oT.Result + $eT.Result).Trim()
}
function Split-Lines([string]$s) { return @($s -split "\r?\n" | Where-Object { $_ -ne '' }) }

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$kit = Join-Path $Stand 'llama-kit'
if (-not (Test-Path -LiteralPath (Join-Path $kit '.git'))) { Say 'ОТКАЗ: нет llama-kit/.git'; Save-Log; exit 2 }

Say '=== шаг 1: покрытие kit-all против kit-all-sync (patch-id) ==='
foreach ($b in @('kit-all', 'kit-all-sync', 'bench-3060ti', 'h2d-hooks-head')) {
    $l = Run-Git $kit @('log', '-1', '--format=%h %ad %s', '--date=short', $b)
    Say ("  {0,-16} {1}" -f $b, $l)
}
$cherry = Split-Lines (Run-Git $kit @('cherry', '-v', 'kit-all-sync', 'kit-all'))
Say ("  git cherry kit-all-sync kit-all: {0} строк" -f $cherry.Count)
$plus = @($cherry | Where-Object { $_ -like '+*' })
$minus = @($cherry | Where-Object { $_ -like '-*' })
Say ("      не доехало в sync (+): {0}; уже есть (-): {1}" -f $plus.Count, $minus.Count)
foreach ($l in @($plus | Select-Object -First 20)) { Say ("      | {0}" -f $l) }

Say ''
Say '=== шаг 2: маркеры наших патчей по содержимому ==='
$marks = @(
    @{ n = 'счётчик графа'; p = 'GGML_CUDA_GRAPH_NODES' },
    @{ n = 'upload-stream'; p = 'upload_stream|UPLOAD_STREAM|stream_upload|ggml_cuda_upload' },
    @{ n = 'n_copies планировщика'; p = 'sched_get_n_copies|n_copies\s*=|set_n_copies' },
    @{ n = 'moe-cache'; p = 'moe_cache|MOE_CACHE|moe-cache' },
    @{ n = 'h2d hooks'; p = 'h2d_hook|H2D_HOOK|ggml_cuda_h2d' },
    @{ n = 'lazy/att рычаги'; p = 'STRATA_Q36|lazy_att|LAZY_ATT' }
)
foreach ($t in @('llama-kit', 'llama.cpp', 'llama-master')) {
    $d = Join-Path $Stand $t
    Say ''
    Say ("  --- {0} ---" -f $t)
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { Say '      НЕТ каталога'; continue }
    $roots = @('ggml\src\ggml-cuda', 'src', 'common', 'tools\server', 'ggml\include') |
             ForEach-Object { Join-Path $d $_ } | Where-Object { Test-Path -LiteralPath $_ -PathType Container }
    $files = @(foreach ($r in $roots) { Get-ChildItem -LiteralPath $r -Recurse -File -Include '*.cu', '*.cuh', '*.cpp', '*.h', '*.c' -ErrorAction SilentlyContinue })
    Say ("      файлов в зоне: {0}" -f $files.Count)
    foreach ($m in $marks) {
        $hits = @($files | Select-String -Pattern $m.p -ErrorAction SilentlyContinue)
        $byFile = @($hits | Group-Object Path)
        Say ("      {0,-22} строк: {1}, файлов: {2}" -f $m.n, $hits.Count, $byFile.Count)
        foreach ($h in @($hits | Select-Object -First 2)) {
            Say ("          | {0}:{1} {2}" -f (Split-Path -Leaf $h.Path), $h.LineNumber, $h.Line.Trim())
        }
    }
}

Say ''
Say '=== шаг 3: коммиты патчей по git log --all --grep ==='
foreach ($g in @('upload', 'n_copies', 'moe-cache', 'h2d', 'GRAPH_NODES', 'патч')) {
    $lg = Split-Lines (Run-Git $kit @('log', '--all', '--oneline', '--grep', $g, '-i', '-6'))
    Say ("  grep '{0}': {1}" -f $g, $lg.Count)
    foreach ($l in @($lg | Select-Object -First 4)) { Say ("      | {0}" -f $l) }
}

Say ''
Say '=== шаг 4: чем CI подаёт -LlamaSrc ==='
foreach ($w in @('kit-build.yml', 'kit-release.yml')) {
    $p = Join-Path $Stand ('engine\.github\workflows\' + $w)
    if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { Say ("  {0}: НЕТ" -f $w); continue }
    $hits = @(Select-String -LiteralPath $p -Pattern 'LlamaSrc|llama-kit|llama\.cpp|StrataSrc|build_kit\.ps1|-Arch|repository:|ref:' -ErrorAction SilentlyContinue)
    Say ("  {0}: {1} строк" -f $w, $hits.Count)
    foreach ($h in @($hits | Select-Object -First 18)) { Say ("      :{0} {1}" -f $h.LineNumber, $h.Line.Trim()) }
}
Save-Log
exit 0
