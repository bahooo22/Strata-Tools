#Requires -Version 7.0
<#
.SYNOPSIS
    Где лежат патчи форка для llama и чем CI собирает комплект (задача #361, просьба «с моим патчем»).

.DESCRIPTION
    kit481 показал: в llama-kit (kit-all-sync) маркеров super-chunk / FA mma / strata_cuda_mmq /
    q4k-down / MoE-copy нет, а exe комплекта собран с 9eea01094 (не HEAD). Прежде чем собирать,
    скрипт снимает: маркеры по содержимому во всех деревьях llama, ветки и коммиты с патчами по
    git log --all --grep, фактические строки совпадения n_copies (чтобы не принять апстрим за наш
    патч), param-блок и строки поиска тулчейна в build_kit.ps1, готовые build-каталоги и их
    CMakeCache (CMAKE_HOME_DIRECTORY - ловушка перенесённого кэша от 10.11).

    Коды возврата: 0 - разведка снята; 2 - не состоялась (нет деревьев).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$WorkDir = 'E:\tmp\kit482',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit482-patches.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit482-patches.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit482-patches.log'))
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
    if (-not $p.WaitForExit(90000)) { try { $p.Kill() } catch { }; return '' }
    $p.WaitForExit()
    return ($oT.Result + $eT.Result).Trim()
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$trees = @('llama-kit', 'llama.cpp', 'llama-master')
$marks = @(
    @{ n = 'super-chunk'; p = 'super_chunk|SUPER_CHUNK|super-chunk|n_super' },
    @{ n = 'FA mma'; p = 'fa_mma|FA_MMA|mma_fa|fattn_mma' },
    @{ n = 'strata_cuda_mmq'; p = 'strata_cuda_mmq|STRATA_CUDA_MMQ' },
    @{ n = 'q4k-down'; p = 'q4k_down|Q4K_DOWN|down_experts' },
    @{ n = 'MoE-copy'; p = 'moe_copy|MOE_COPY|moe-copy' },
    @{ n = 'server-impl'; p = 'llama-server-impl|LLAMA_SERVER_IMPL|server_impl' },
    @{ n = 'STRATA_ env'; p = 'STRATA_[A-Z_]+' }
)
$any = $false
foreach ($t in $trees) {
    $d = Join-Path $Stand $t
    Say ''
    Say ("=== {0} ===" -f $t)
    if (-not (Test-Path -LiteralPath (Join-Path $d '.git'))) { Say '  нет .git - не меряется'; continue }
    $any = $true
    Say ("  HEAD: {0}" -f (Run-Git $d @('log', '-1', '--format=%h %s')))
    $br = @(Run-Git $d @('branch', '-a', '--format=%(refname:short)') -split "`n" | Where-Object { $_ -ne '' })
    Say ("  веток: {0}" -f $br.Count)
    foreach ($b in @($br | Select-Object -First 14)) { Say ("      | {0}" -f $b.Trim()) }
    Say '  маркеры по содержимому (ggml/src, src, common, tools/server):'
    $roots = @('ggml\src', 'src', 'common', 'tools\server') | ForEach-Object { Join-Path $d $_ } |
             Where-Object { Test-Path -LiteralPath $_ -PathType Container }
    $files = @(foreach ($r in $roots) { Get-ChildItem -LiteralPath $r -Recurse -File -Include '*.cu', '*.cuh', '*.cpp', '*.h', '*.c' -ErrorAction SilentlyContinue })
    Say ("      файлов в зоне поиска: {0}" -f $files.Count)
    foreach ($m in $marks) {
        $hits = @($files | Select-String -Pattern $m.p -List -ErrorAction SilentlyContinue)
        Say ("      {0,-18} файлов: {1}" -f $m.n, $hits.Count)
        foreach ($h in @($hits | Select-Object -First 2)) {
            Say ("          | {0}:{1} {2}" -f ($h.Path -replace [regex]::Escape($d), ''), $h.LineNumber, $h.Line.Trim())
        }
    }
    Say '  коммиты с патчами по git log --all --grep:'
    foreach ($g in @('super', 'mma', 'q4k', 'moe', 'impl', 'анлок', 'патч')) {
        $lg = @(Run-Git $d @('log', '--all', '--oneline', '--grep', $g, '-i', '-8') -split "`n" | Where-Object { $_ -ne '' })
        Say ("      grep '{0}': {1} коммитов" -f $g, $lg.Count)
        foreach ($l in @($lg | Select-Object -First 3)) { Say ("          | {0}" -f $l.Trim()) }
    }
}
if (-not $any) { Say 'ОТКАЗ: ни одного дерева llama с .git'; Save-Log; exit 2 }

Say ''
Say '=== вход сборки: build_kit.ps1 ==='
$bk = Join-Path $Stand 'engine\packaging\kit\ci\build_kit.ps1'
if (Test-Path -LiteralPath $bk -PathType Leaf) {
    Say ("  {0} ({1} Б)" -f $bk, (Get-Item -LiteralPath $bk).Length)
    $head = @(Get-Content -LiteralPath $bk -TotalCount 60 -Encoding UTF8)
    Say '  --- первые 60 строк ---'
    $i = 0
    foreach ($l in $head) { $i++; Say ("    {0,3}| {1}" -f $i, $l) }
    $hits = @(Select-String -LiteralPath $bk -Pattern 'param\(|\[string\]\$|\[switch\]\$|cmake\.exe|VsDevCmd|vcvars|vswhere|--preset|CMAKE_CUDA_ARCHITECTURES|GGML_CUDA|BuildDir' -ErrorAction SilentlyContinue)
    Say ("  --- строки тулчейна/параметров: {0} ---" -f $hits.Count)
    foreach ($h in @($hits | Select-Object -First 40)) { Say ("    :{0} {1}" -f $h.LineNumber, $h.Line.Trim()) }
} else { Say '  build_kit.ps1 НЕТ' }

Say ''
Say '=== готовые build-каталоги и их кэш ==='
foreach ($t in $trees) {
    $d = Join-Path $Stand $t
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { continue }
    foreach ($b in @(Get-ChildItem -LiteralPath $d -Directory -Filter 'build*' -ErrorAction SilentlyContinue)) {
        $cache = Join-Path $b.FullName 'CMakeCache.txt'
        Say ("  {0}\{1}" -f $t, $b.Name)
        if (-not (Test-Path -LiteralPath $cache -PathType Leaf)) { Say '      CMakeCache.txt: НЕТ'; continue }
        Say ("      кэш: {0} Б, изменён {1}" -f (Get-Item -LiteralPath $cache).Length, (Get-Item -LiteralPath $cache).LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
        foreach ($k in @('CMAKE_HOME_DIRECTORY', 'CMAKE_CUDA_ARCHITECTURES', 'CMAKE_BUILD_TYPE', 'GGML_CUDA', 'LLAMA_SERVER_IMPL', 'CMAKE_GENERATOR:')) {
            $l = @(Select-String -LiteralPath $cache -Pattern ("^" + [regex]::Escape($k)) -ErrorAction SilentlyContinue | Select-Object -First 1)
            if ($l.Count) { Say ("      {0}" -f $l[0].Line.Trim()) }
        }
        $exe = Join-Path $b.FullName 'bin\llama-server.exe'
        if (Test-Path -LiteralPath $exe -PathType Leaf) {
            Say ("      bin\llama-server.exe: {0} Б, {1}" -f (Get-Item -LiteralPath $exe).Length, (Get-Item -LiteralPath $exe).LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
        }
    }
}
Save-Log
exit 0
