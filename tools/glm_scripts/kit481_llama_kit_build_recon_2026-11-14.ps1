#Requires -Version 7.0
<#
.SYNOPSIS
    Разведка перед пересборкой llama для portable-комплекта с патчами форка (задача #361).

.DESCRIPTION
    Комплектный llama-server.exe (build 12343, commit 9eea01094) падает с 0xC0000005 до загрузки
    модели; мера kit478 закрыла гипотезу mmap (9 значений + контроль умирают одинаково). Просьба
    пользователя - собрать llama в portable с патчами форка. Прежде чем собирать, скрипт снимает
    факты, а не догадки:
      1 какие деревья llama есть на стенде, их HEAD/ветка/грязь и есть ли в них коммит 9eea01094;
      2 маркеры наших патчей в дереве-кандидате (super-chunk, n_copies/upload-stream, FA mma,
        strata_cuda_mmq, q4k-down-experts) - по содержимому, не по памяти;
      3 чем CI собирает комплект: preset/флаги cmake из packaging/kit/ci и .github/workflows;
      4 тулчейн на месте: cmake, cl, CUDA_PATH, nvcc.

    Коды возврата: 0 - разведка снята; 2 - не состоялась (нет git, нет ни одного дерева).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$Commit = '9eea01094',
    [string]$WorkDir = 'E:\tmp\kit481',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit481-recon.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit481-recon.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit481-recon.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Run-Git([string]$repo, [string[]]$argv) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = 'git'
    $psi.ArgumentList.Add('-C'); $psi.ArgumentList.Add($repo)
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit(60000)) { try { $p.Kill() } catch { }; return '' }
    $p.WaitForExit()
    return ($oT.Result + $eT.Result).Trim()
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Say 'ОТКАЗ: нет git в PATH'; Save-Log; exit 2 }

Say '=== шаг 1: деревья llama на стенде ==='
$trees = @('llama-kit', 'llama.cpp', 'llama-master', 'engine-kit-kitall', 'engine', 'harness', 'unlock')
$found = 0
foreach ($t in $trees) {
    $d = Join-Path $Stand $t
    Say ''
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { Say ("  {0}: НЕТ каталога" -f $t); continue }
    if (-not (Test-Path -LiteralPath (Join-Path $d '.git'))) { Say ("  {0}: есть, но без .git (не репозиторий)" -f $t); continue }
    $found++
    $head = Run-Git $d @('rev-parse', '--short', 'HEAD')
    $br = Run-Git $d @('rev-parse', '--abbrev-ref', 'HEAD')
    $subj = Run-Git $d @('log', '-1', '--format=%s')
    $dirty = @(Run-Git $d @('status', '--porcelain') -split "`n" | Where-Object { $_ -ne '' })
    Say ("  {0}: HEAD={1} ветка={2} грязных={3}" -f $t, $head, $br, $dirty.Count)
    Say ("      subject: {0}" -f $subj)
    $has = Run-Git $d @('cat-file', '-t', $Commit)
    $anc = Run-Git $d @('merge-base', '--is-ancestor', $Commit, 'HEAD')
    Say ("      коммит комплекта {0}: cat-file={1}" -f $Commit, $(if ($has) { $has } else { 'нет' }))
    foreach ($x in @($dirty | Select-Object -First 5)) { Say ("      грязь| {0}" -f $x) }
}
if ($found -eq 0) { Say ''; Say 'ОТКАЗ: ни одного репозитория на стенде - разведка не состоялась'; Save-Log; exit 2 }

Say ''
Say '=== шаг 2: маркеры патчей форка в llama-kit (по содержимому) ==='
$kit = Join-Path $Stand 'llama-kit'
$marks = @(
    @{ n = 'super-chunk'; p = 'super_chunk|SUPER_CHUNK|super-chunk' },
    @{ n = 'n_copies/upload-stream'; p = 'n_copies|upload_stream|UPLOAD_STREAM' },
    @{ n = 'FA mma'; p = 'fa_mma|FA_MMA|mma_q' },
    @{ n = 'strata_cuda_mmq'; p = 'strata_cuda_mmq|STRATA_CUDA_MMQ' },
    @{ n = 'q4k-down-experts'; p = 'q4k_down|Q4K_DOWN|down_experts' },
    @{ n = 'MoE-copy'; p = 'moe_copy|MOE_COPY' }
)
if (Test-Path -LiteralPath $kit -PathType Container) {
    foreach ($m in $marks) {
        $hits = @(Get-ChildItem -LiteralPath $kit -Recurse -File -Include '*.c', '*.cpp', '*.h', '*.cu', '*.cuh', 'CMakeLists.txt' -ErrorAction SilentlyContinue |
                  Where-Object { $_.FullName -notmatch '\\build|\\\.git\\' } |
                  Select-String -Pattern $m.p -List -ErrorAction SilentlyContinue)
        Say ("  {0,-22} файлов с маркером: {1}" -f $m.n, $hits.Count)
        foreach ($h in @($hits | Select-Object -First 3)) {
            Say ("      | {0}" -f ($h.Path -replace [regex]::Escape($kit), ''))
        }
    }
    $presets = Join-Path $kit 'CMakePresets.json'
    if (Test-Path -LiteralPath $presets -PathType Leaf) {
        Say ("  CMakePresets.json: {0} Б" -f (Get-Item -LiteralPath $presets).Length)
        $j = Get-Content -LiteralPath $presets -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in @($j.configurePresets)) { Say ("      preset: {0}" -f $p.name) }
    } else { Say '  CMakePresets.json: НЕТ' }
} else { Say '  llama-kit нет - маркеры не снять' }

Say ''
Say '=== шаг 3: чем CI собирает комплект ==='
$ciDirs = @((Join-Path $Stand 'engine\packaging\kit\ci'), (Join-Path $Stand 'engine\.github\workflows'),
            (Join-Path $Stand '.github\workflows'))
foreach ($d in $ciDirs) {
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { Say ("  {0}: НЕТ" -f $d); continue }
    Say ("  {0}:" -f $d)
    foreach ($f in @(Get-ChildItem -LiteralPath $d -File | Sort-Object Name)) {
        Say ("      {0} ({1} Б)" -f $f.Name, $f.Length)
    }
}
$grepFiles = @(Get-ChildItem -LiteralPath (Join-Path $Stand 'engine\packaging\kit') -Recurse -File -Include '*.ps1', '*.yml' -ErrorAction SilentlyContinue)
foreach ($f in $grepFiles) {
    $hits = @(Select-String -LiteralPath $f.FullName -Pattern 'cmake|--preset|-DLLAMA_|CMAKE_CUDA_ARCHITECTURES|build-kit' -ErrorAction SilentlyContinue)
    if ($hits.Count -eq 0) { continue }
    Say ''
    Say ("  строки сборки в {0}:" -f ($f.FullName -replace [regex]::Escape($Stand), ''))
    foreach ($h in @($hits | Select-Object -First 12)) { Say ("      :{0} {1}" -f $h.LineNumber, $h.Line.Trim()) }
}

Say ''
Say '=== шаг 4: тулчейн ==='
foreach ($c in @('cmake', 'ninja', 'cl', 'nvcc')) {
    $g = Get-Command $c -ErrorAction SilentlyContinue
    Say ("  {0,-6}: {1}" -f $c, $(if ($g) { $g.Source } else { 'НЕТ в PATH' }))
}
Say ("  CUDA_PATH: {0}" -f $(if ($env:CUDA_PATH) { $env:CUDA_PATH } else { 'не задан' }))
Say ("  VCToolsInstallDir: {0}" -f $(if ($env:VCToolsInstallDir) { $env:VCToolsInstallDir } else { 'не задан' }))
$vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $vswhere -PathType Leaf) {
    $vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    Say ("  VS с C++: {0}" -f $(if ($vs) { $vs } else { 'не найден' }))
} else { Say '  vswhere: НЕТ' }
Save-Log
exit 0
