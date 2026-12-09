#Requires -Version 7.0
<#
.SYNOPSIS
    Продолжение локальной сборки kit502: реестр зависимостей, упаковка, приёмка stage.

.DESCRIPTION
    kit502 упал на упаковке rc=2 «нет обязательных файлов (1): runtime-deps.json»: этот файл в
    CI пишет отдельный шаг «Реестр нативных зависимостей бинарников» (kit_dll_deps.py + dumpbin),
    а локальный скрипт его не повторял. Здесь шаг воспроизведён тем же носителем и теми же
    аргументами, что в .github/workflows/kit-release.yml, после чего упаковка и приёмка stage.
    Меры сборки (build-measure.json, elf-proof.json) уже лежат в -Measures и заново не снимаются.

    Коды возврата: 0 - упаковано и принято; 1 - шаг упал; 2 - нет входа.
#>
[CmdletBinding()]
param(
    [string]$Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string]$StrataBuild = 'C:\Projects\Strata-3060Ti\engine\build-kit',
    [string]$LlamaBuild = 'F:\tmp\kit487-build-llama',
    [string]$Measures = 'F:\tmp\kit502-dist',
    [string]$Stage = 'F:\tmp\kit502-stage\gpu-infer-kit',
    [string]$CudaBin = 'F:\CUDA\cuda-13.3-kit\bin',
    [string]$VendorStage = 'E:\tmp\kit-vendor-test',
    [string]$Version = '2026-11-14',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$WorkDir = 'E:\tmp\kit503',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit503-local-pack.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try { Set-Content -LiteralPath (Join-Path $Store 'kit503-local-pack.log') -Value $txt -Encoding UTF8 -ErrorAction Stop } catch { }
    }
}
function Run-Step([string]$what, [string]$exe, [string[]]$argv, [string]$logFile) {
    Say ''
    Say ("=== {0} ===" -f $what)
    Say ("  {0} {1}" -f $exe, ($argv -join ' '))
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 15
        if ($sw.Elapsed.TotalMinutes -gt 60) { try { $p.Kill() } catch { }; Say '  ОТКАЗ: шаг не завершился за 60 мин'; break }
    }
    $p.WaitForExit()
    $txt = $oT.Result + "`r`n--- stderr ---`r`n" + $eT.Result
    Set-Content -LiteralPath $logFile -Value $txt -Encoding UTF8
    $lines = @($txt -split "`r?`n" | Where-Object { $_ -ne '' })
    Say ("  rc={0}, время={1} мин, лог={2} ({3} Б)" -f $p.ExitCode, [int]$sw.Elapsed.TotalMinutes, $logFile, (Get-Item -LiteralPath $logFile).Length)
    foreach ($l in @($lines | Select-Object -Last 15)) { Say ("    | {0}" -f $l.Trim()) }
    return $p.ExitCode
}
function Test-Server([string]$bin, [string]$model, [int]$port, [int]$waitSec) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = (Join-Path $bin 'llama-server.exe')
    foreach ($x in @('-m', $model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
                     '--port', [string]$port, '--threads', '8')) { $psi.ArgumentList.Add($x) }
    $psi.WorkingDirectory = $bin
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    $sw = [System.Diagnostics.Stopwatch]::StartNew(); $alive = $false; $html = 0
    while ($sw.Elapsed.TotalSeconds -lt $waitSec) {
        if ($p.HasExited) { break }
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/props" -UseBasicParsing -TimeoutSec 3 -SkipHttpErrorCheck
            if ($r.StatusCode -eq 200) {
                $alive = $true
                try { $h = Invoke-WebRequest -Uri "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 5 -SkipHttpErrorCheck; $html = ([string]$h.Content).Length } catch { }
                break
            }
        } catch { }
        Start-Sleep -Milliseconds 400
    }
    if ($alive) { Say ("  llama/{0}: ЖИВ, / = {1} Б" -f $port, $html) }
    else { Say ("  llama/{0}: УМЕР, код={1}" -f $port, $(if ($p.HasExited) { $p.ExitCode } else { 'жив но нет /props' })) }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    return $alive
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
foreach ($p in @($Engine, $StrataBuild, $LlamaBuild, $Measures, $CudaBin, $VendorStage)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "ОТКАЗ: нет входа $p"; Save-Log; exit 2 }
}
$pwshExe = (Get-Process -Id $PID).Path

Say '=== шаг 0: реестр нативных зависимостей (как шаг CI) ==='
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$dumpbin = $null
if (Test-Path -LiteralPath $vswhere) {
    $dumpbin = (& $vswhere -latest -find '**\bin\Hostx64\x64\dumpbin.exe' 2>$null | Select-Object -First 1)
}
if (-not $dumpbin) { Say 'ОТКАЗ: dumpbin.exe не найден - проверка не состоялась'; Save-Log; exit 2 }
$bins = @(
    (Join-Path $StrataBuild 'strata-q36.exe'), (Join-Path $StrataBuild 'strata.exe'),
    (Join-Path $StrataBuild 'strata_kq.dll'),
    (Join-Path $LlamaBuild 'bin\llama-server.exe'), (Join-Path $LlamaBuild 'bin\ggml-cuda.dll'),
    (Join-Path $LlamaBuild 'bin\ggml-base.dll'), (Join-Path $LlamaBuild 'bin\llama.dll'))
$depsOut = Join-Path $Measures 'runtime-deps.json'
$a = @((Join-Path $Engine 'packaging\kit\ci\kit_dll_deps.py'))
foreach ($b in $bins) { $a += @('--bin', $b) }
$a += @('--dumpbin', $dumpbin, '--cuda-bin', $CudaBin, '--extra-dir', (Join-Path $LlamaBuild 'bin'), '--out', $depsOut)
$rc0 = Run-Step 'kit_dll_deps' 'python' (@('-X', 'utf8') + $a) (Join-Path $WorkDir 'deps.out')
if ($rc0 -ne 0) { Say 'ОТКАЗ: реестр зависимостей упал'; Save-Log; exit 1 }
if (-not (Test-Path -LiteralPath $depsOut)) { Say "ОТКАЗ: нет $depsOut"; Save-Log; exit 1 }
Say ("  runtime-deps.json: {0} Б" -f (Get-Item -LiteralPath $depsOut).Length)

Say ''
Say '=== шаг 1: упаковка комплекта ==='
$packKit = Join-Path $Engine 'packaging\kit\ci\pack_kit.ps1'
$rc1 = Run-Step 'pack_kit' $pwshExe @(
    '-NoProfile', '-NonInteractive', '-File', $packKit,
    '-StrataBuild', $StrataBuild, '-LlamaBuild', $LlamaBuild,
    '-Measures', $Measures, '-Stage', $Stage, '-CudaBin', $CudaBin,
    '-RepoSrc', $Engine, '-VendorStage', $VendorStage, '-Version', $Version) (Join-Path $WorkDir 'pack-kit.out')
if ($rc1 -ne 0) { Say 'ОТКАЗ: упаковка упала'; Save-Log; exit 1 }

Say ''
Say '=== шаг 2: приёмка stage ==='
$stageBin = Join-Path $Stage 'bin'
$okL = Test-Server $stageBin $Model 8832 90
foreach ($n in @('llama-server.exe', 'strata.exe', 'strata-q36.exe', 'strata_kq.dll')) {
    $p = Join-Path $stageBin $n
    Say ("  {0,-18} {1}" -f $n, $(if (Test-Path -LiteralPath $p) { '{0} Б' -f (Get-Item -LiteralPath $p).Length } else { 'НЕТ' }))
}
$miss = @()
foreach ($rel in @('kit\serve\server.py', 'kit\serve\web\index.html', 'kit\serve\chat_template.jinja',
                   'kit\tools\strata_tokenizer.py', 'kit\runtime\python\python.exe', 'kit\start.ps1',
                   'START.bat', 'runtime-deps.json', 'elf-proof.json', 'build-measure.json', 'kit-weight.json')) {
    $e = Test-Path -LiteralPath (Join-Path $Stage $rel)
    Say ("  {0,-40} {1}" -f $rel, $(if ($e) { 'есть' } else { 'НЕТ' }))
    if (-not $e) { $miss += $rel }
}
$vend = @(Get-ChildItem -LiteralPath (Join-Path $Stage 'kit\vendor') -Recurse -File -ErrorAction SilentlyContinue)
Say ("  kit\vendor: {0} файлов" -f $vend.Count)
$zip = Get-ChildItem -LiteralPath (Split-Path -Parent $Stage) -Filter '*.zip' -File -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($zip) { Say ("  архив: {0} ({1} Б)" -f $zip.FullName, $zip.Length) }
Save-Log
if ($okL -and $vend.Count -gt 0 -and $miss.Count -eq 0) { exit 0 } else { exit 1 }
