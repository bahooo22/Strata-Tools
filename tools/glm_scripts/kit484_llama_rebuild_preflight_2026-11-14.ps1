#Requires -Version 7.0
<#
.SYNOPSIS
    Префлайт пересборки llama из llama-kit (kit-all-sync) с патчами форка для portable-комплекта.

.DESCRIPTION
    kit483 доказал: патчи форка (GGML_CUDA_GRAPH_NODES, GGML_CUDA_UPLOAD_STREAM, moe-cache,
    n_copies планировщика) лежат в llama-kit HEAD 493b7973f, git cherry kit-all-sync kit-all = 0,
    а CI kit-release.yml уже подаёт -LlamaSrc из LLAMA_REF=kit-all-sync. Локальный exe комплекта
    собран с 9eea01094 (не HEAD) и датирован 12.11 15:02, поэтому пересборка нужна. Прежде чем
    жечь часы CUDA-сборки, скрипт мерит вход, а не угадывает:
      1 свободное место на дисках (C: занят на 94 %, сборка multi-arch 86;89;120 объёмная);
      2 установленные CUDA и версия cublas в комплекте (в stage cublas 13.5.1, CUDA_PATH 13.3);
      3 ggml-деревья на стенде и их HEAD (CI подаёт GGML_PIN отдельно);
      4 тулчейн: VS, vcvars64, cmake/ninja внутри VS;
      5 build_kit.ps1 -SelfTest (мерка входа без тулчейна) и обязательные параметры;
      6 существующий каталог сборки: объём и кэш (ловушка CMAKE_HOME_DIRECTORY от 10.11).

    Коды возврата: 0 - префлайт снят; 2 - не состоялся (нет build_kit.ps1 или selftest провален).
#>
[CmdletBinding()]
param(
    [string]$Stand = 'C:\Projects\Strata-3060Ti',
    [string]$WorkDir = 'E:\tmp\kit484',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit484-preflight.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit484-preflight.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit484-preflight.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Invoke-Capture([string]$exe, [string[]]$argv, [int]$timeoutMs) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($timeoutMs)) { try { $p.Kill() } catch { }; return @{ Rc = -99; Out = $oT.Result; Err = 'таймаут' } }
    $p.WaitForExit()
    return @{ Rc = $p.ExitCode; Out = $oT.Result; Err = $eT.Result }
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Say '=== шаг 1: свободное место ==='
foreach ($d in @(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Name -in 'C', 'E', 'F', 'G' })) {
    $free = if ($d.Free) { [math]::Round($d.Free / 1GB, 1) } else { 0 }
    $used = if ($d.Used) { [math]::Round($d.Used / 1GB, 1) } else { 0 }
    Say ("  {0}: свободно {1} ГБ, занято {2} ГБ" -f $d.Name, $free, $used)
}

Say ''
Say '=== шаг 2: CUDA на стенде и cublas в комплекте ==='
$cudaRoot = 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA'
if (Test-Path -LiteralPath $cudaRoot -PathType Container) {
    foreach ($v in @(Get-ChildItem -LiteralPath $cudaRoot -Directory | Sort-Object Name)) {
        $nvcc = Join-Path $v.FullName 'bin\nvcc.exe'
        $cublas = @(Get-ChildItem -LiteralPath (Join-Path $v.FullName 'bin') -Filter 'cublas64_*.dll' -ErrorAction SilentlyContinue)
        Say ("  {0}: nvcc={1}, cublas={2}" -f $v.Name, (Test-Path -LiteralPath $nvcc), (($cublas | ForEach-Object { $_.Name }) -join ','))
    }
} else { Say "  $cudaRoot : НЕТ" }
Say ("  CUDA_PATH={0}" -f $env:CUDA_PATH)
$stageBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin'
foreach ($n in @('cublas64_13.dll', 'cublasLt64_13.dll', 'ggml-cuda.dll')) {
    $p = Join-Path $stageBin $n
    if (Test-Path -LiteralPath $p -PathType Leaf) {
        $vi = (Get-Item -LiteralPath $p).VersionInfo
        Say ("  комплект {0}: {1} Б, версия={2}" -f $n, (Get-Item -LiteralPath $p).Length, $vi.FileVersion)
    }
}

Say ''
Say '=== шаг 3: ggml-деревья на стенде ==='
foreach ($d in @(Get-ChildItem -LiteralPath $Stand -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'ggml|llama' })) {
    $g = Join-Path $d.FullName '.git'
    if (Test-Path -LiteralPath $g) {
        $head = Invoke-Capture 'git' @('-C', $d.FullName, 'log', '-1', '--format=%h %s') 30000
        Say ("  {0}: {1}" -f $d.Name, ($head.Out -split "`r?`n" | Select-Object -First 1))
    } else { Say ("  {0}: без .git" -f $d.Name) }
    $sub = Join-Path $d.FullName 'ggml'
    if (Test-Path -LiteralPath $sub -PathType Container) {
        $sg = Join-Path $sub '.git'
        Say ("      ggml/: есть, .git={0}" -f (Test-Path -LiteralPath $sg))
    }
}
$ggmlPin = @(Select-String -LiteralPath (Join-Path $Stand 'engine\.github\workflows\kit-release.yml') -Pattern 'GGML_PIN|GGML_REPO|LLAMA_REF|ARCH:' -ErrorAction SilentlyContinue)
foreach ($h in $ggmlPin) { Say ("  CI :{0} {1}" -f $h.LineNumber, $h.Line.Trim()) }

Say ''
Say '=== шаг 4: тулчейн ==='
$vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
$vs = ''
if (Test-Path -LiteralPath $vswhere -PathType Leaf) {
    $vs = (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
}
Say ("  VS: {0}" -f $(if ($vs) { $vs } else { 'не найден' }))
if ($vs) {
    foreach ($rel in @('VC\Auxiliary\Build\vcvars64.bat',
                       'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe',
                       'Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe')) {
        $p = Join-Path $vs $rel
        Say ("      {0}: {1}" -f $rel, $(if (Test-Path -LiteralPath $p -PathType Leaf) { 'есть' } else { 'НЕТ' }))
    }
}

Say ''
Say '=== шаг 5: build_kit.ps1 -SelfTest и обязательные параметры ==='
$bk = Join-Path $Stand 'engine\packaging\kit\ci\build_kit.ps1'
if (-not (Test-Path -LiteralPath $bk -PathType Leaf)) { Say 'ОТКАЗ: нет build_kit.ps1'; Save-Log; exit 2 }
$pwshExe = (Get-Process -Id $PID).Path
$st = Invoke-Capture $pwshExe @('-NoProfile', '-NonInteractive', '-File', $bk, '-SelfTest') 300000
$stl = @($st.Out -split "`r?`n" | Where-Object { $_ -ne '' })
Say ("  rc={0}, строк={1}" -f $st.Rc, $stl.Count)
foreach ($l in @($stl | Select-Object -Last 12)) { Say ("    | {0}" -f $l.Trim()) }
if ($st.Rc -ne 0) { Say 'ОТКАЗ: selftest входа сборки провален - собирать нечем'; Save-Log; exit 2 }
$need = @(Select-String -LiteralPath $bk -Pattern 'throw ".*(нет|не задан|пуст|обязателен)' -ErrorAction SilentlyContinue)
Say ("  строк отказа по входу: {0}" -f $need.Count)
foreach ($h in @($need | Select-Object -First 14)) { Say ("    :{0} {1}" -f $h.LineNumber, $h.Line.Trim()) }

Say ''
Say '=== шаг 6: существующие каталоги сборки llama ==='
foreach ($t in @('llama-kit', 'llama-master', 'llama.cpp')) {
    $d = Join-Path $Stand $t
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { continue }
    foreach ($b in @(Get-ChildItem -LiteralPath $d -Directory -Filter 'build*' -ErrorAction SilentlyContinue)) {
        $sz = (Get-ChildItem -LiteralPath $b.FullName -Recurse -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum)
        Say ("  {0}\{1}: {2} файлов / {3} ГБ" -f $t, $b.Name, $sz.Count, [math]::Round($sz.Sum / 1GB, 2))
        $cache = Join-Path $b.FullName 'CMakeCache.txt'
        if (Test-Path -LiteralPath $cache -PathType Leaf) {
            foreach ($k in @('CMAKE_HOME_DIRECTORY', 'CMAKE_CUDA_ARCHITECTURES', 'CMAKE_CUDA_COMPILER:')) {
                $l = @(Select-String -LiteralPath $cache -Pattern ('^' + [regex]::Escape($k)) -ErrorAction SilentlyContinue | Select-Object -First 1)
                if ($l.Count) { Say ("      {0}" -f $l[0].Line.Trim()) }
            }
        }
    }
}
Save-Log
exit 0
