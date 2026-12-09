#Requires -Version 7.0
<#
.SYNOPSIS
    Локальная полная сборка portable-комплекта: меры обоих движков, упаковка, приёмка.

.DESCRIPTION
    Пользователь: собрать полностью локально и проверить до GitHub. Скрипт не изобретает шаги CI,
    а повторяет их штатными носителями:
      1 build_kit.ps1 -Engines "strata;llama" -Arch 86;89;120 -SkipProbe: мерами покрыты ОБА
        движка (частичный прогон пишет *.partial.json, объединённые меры даёт только оба);
        каталоги сборки уже готовы, поэтому шаг инкрементальный;
      2 pack_kit.ps1 с -Stage, -CudaBin и -VendorStage (колёса из E:\tmp\kit-vendor-test);
      3 приёмка stage: версии, /props и / у Страты и llama, размеры zip.
    Любой ненулевой код возврата шага останавливает цепочку: упаковка не должна собираться на
    непроверенных мерах.

    Коды возврата: 0 - собрано и принято; 1 - шаг упал; 2 - нет входа.
#>
[CmdletBinding()]
param(
    [string]$StrataSrc = 'C:\Projects\Strata-3060Ti\engine',
    [string]$LlamaSrc = 'C:\Projects\Strata-3060Ti\llama-kit',
    [string]$GgmlDir = 'C:\Projects\Strata-3060Ti\llama-3cf',
    [string]$Cuda = 'F:\CUDA\cuda-13.3',
    [string]$CudaBin = 'F:\CUDA\cuda-13.3-kit\bin',
    [string]$Vs = 'f:\Program Files\Microsoft Visual Studio\18\Professional',
    [string]$StrataBuildDir = 'C:\Projects\Strata-3060Ti\engine\build-kit',
    [string]$LlamaBuildDir = 'F:\tmp\kit487-build-llama',
    [string]$Out = 'F:\tmp\kit502-dist',
    [string]$Stage = 'F:\tmp\kit502-stage\gpu-infer-kit',
    [string]$VendorStage = 'E:\tmp\kit-vendor-test',
    [string]$Version = '2026-11-14',
    [string]$Arch = '86;89;120',
    [string]$WorkDir = 'E:\tmp\kit502',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit502-local-build.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit502-local-build.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit502-local-build.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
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
        Start-Sleep -Seconds 30
        Say ("  ... {0} мин" -f [int]$sw.Elapsed.TotalMinutes)
        if ($sw.Elapsed.TotalMinutes -gt 240) { try { $p.Kill() } catch { }; Say '  ОТКАЗ: шаг не завершился за 240 мин'; break }
    }
    $p.WaitForExit()
    $txt = $oT.Result + "`r`n--- stderr ---`r`n" + $eT.Result
    Set-Content -LiteralPath $logFile -Value $txt -Encoding UTF8
    $lines = @($txt -split "`r?`n" | Where-Object { $_ -ne '' })
    Say ("  rc={0}, время={1} мин, лог={2} ({3} Б)" -f $p.ExitCode, [int]$sw.Elapsed.TotalMinutes, $logFile, (Get-Item -LiteralPath $logFile).Length)
    foreach ($l in @($lines | Select-Object -Last 12)) { Say ("    | {0}" -f $l.Trim()) }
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
    if ($alive) { Say ("  llama/{0}: ЖИВ, / = {1} Б" -f $port, $html) } else { Say ("  llama/{0}: УМЕР, код={1}" -f $port, $(if ($p.HasExited) { $p.ExitCode } else { 'жив но нет /props' })) }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    return $alive
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
foreach ($p in @($StrataSrc, $LlamaSrc, $GgmlDir, $Cuda, $CudaBin, $Vs, $StrataBuildDir, $LlamaBuildDir, $VendorStage)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "ОТКАЗ: нет входа $p"; Save-Log; exit 2 }
}
$pwshExe = (Get-Process -Id $PID).Path
$buildKit = Join-Path $StrataSrc 'packaging\kit\ci\build_kit.ps1'
$packKit = Join-Path $StrataSrc 'packaging\kit\ci\pack_kit.ps1'

Say '=== шаг 1: меры обоих движков (build_kit, инкрементально) ==='
$rc1 = Run-Step 'build_kit -Engines strata;llama' $pwshExe @(
    '-NoProfile', '-NonInteractive', '-File', $buildKit,
    '-StrataSrc', $StrataSrc, '-LlamaSrc', $LlamaSrc, '-GgmlDir', $GgmlDir,
    '-Cuda', $Cuda, '-Vs', $Vs, '-Out', $Out,
    '-StrataBuildDir', $StrataBuildDir, '-LlamaBuildDir', $LlamaBuildDir,
    '-Engines', 'strata;llama', '-Arch', $Arch, '-SkipProbe') (Join-Path $WorkDir 'build-kit.out')
if ($rc1 -ne 0) { Say 'ОТКАЗ: сборка мер упала - упаковку не начинаю'; Save-Log; exit 1 }

Say ''
Say '=== шаг 1b: реестр нативных зависимостей (зеркало шага kit-release.yml) ==='
$depsPy = Join-Path $StrataSrc 'packaging\kit\ci\kit_dll_deps.py'
$depsJson = Join-Path $Out 'runtime-deps.json'
$kqDll = Join-Path $StrataBuildDir 'strata_kq.dll'
if (-not (Test-Path -LiteralPath $kqDll)) {
    Say "ОТКАЗ: шаг 1 не дал $kqDll - MMQ-ветка не собрана, реестр строить не из чего"; Save-Log; exit 1
}
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$dumpbin = $null
if (Test-Path -LiteralPath $vswhere) {
    $dumpbin = & $vswhere -latest -find '**\bin\Hostx64\x64\dumpbin.exe' 2>$null | Select-Object -First 1
}
if (-not $dumpbin -or -not (Test-Path -LiteralPath $dumpbin)) {
    $alt = Join-Path $Vs 'bin\Hostx64\x64\dumpbin.exe'
    if (Test-Path -LiteralPath $alt) { $dumpbin = $alt } else { $dumpbin = $null }
}
if (-not $dumpbin) { Say 'ОТКАЗ: dumpbin.exe не найден (ни vswhere, ни -Vs) - проверка не состоялась'; Save-Log; exit 2 }
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { Say 'ОТКАЗ: python не найден в PATH - реестр зависимостей не построить'; Save-Log; exit 2 }
$depArgs = @($depsPy)
foreach ($b in @((Join-Path $StrataBuildDir 'strata-q36.exe'), (Join-Path $StrataBuildDir 'strata.exe'), $kqDll,
                 (Join-Path $LlamaBuildDir 'bin\llama-server.exe'), (Join-Path $LlamaBuildDir 'bin\ggml-cuda.dll'),
                 (Join-Path $LlamaBuildDir 'bin\ggml-base.dll'), (Join-Path $LlamaBuildDir 'bin\llama.dll'))) {
    $depArgs += @('--bin', $b)
}
$depArgs += @('--dumpbin', $dumpbin, '--cuda-bin', $CudaBin,
              '--extra-dir', (Join-Path $LlamaBuildDir 'bin'), '--out', $depsJson)
$rc1b = Run-Step 'kit_dll_deps' $py.Source $depArgs (Join-Path $WorkDir 'runtime-deps.out')
if ($rc1b -ne 0) { Say "ОТКАЗ: kit_dll_deps rc=$rc1b"; Save-Log; exit 1 }
try { Get-Content -LiteralPath $depsJson -Raw | ConvertFrom-Json | Out-Null; Say ("  runtime-deps.json: читается, {0} Б" -f (Get-Item -LiteralPath $depsJson).Length) }
catch { Say "ОТКАЗ: runtime-deps.json не парсится: $($_.Exception.Message)"; Save-Log; exit 1 }

Say ''
Say '=== шаг 2: упаковка комплекта ==='
$rc2 = Run-Step 'pack_kit' $pwshExe @(
    '-NoProfile', '-NonInteractive', '-File', $packKit,
    '-StrataBuild', $StrataBuildDir, '-LlamaBuild', $LlamaBuildDir,
    '-Measures', $Out, '-Stage', $Stage, '-CudaBin', $CudaBin,
    '-RepoSrc', $StrataSrc, '-VendorStage', $VendorStage, '-Version', $Version) (Join-Path $WorkDir 'pack-kit.out')
if ($rc2 -ne 0) { Say 'ОТКАЗ: упаковка упала'; Save-Log; exit 1 }

Say ''
Say '=== шаг 3: приёмка stage ==='
$stageBin = Join-Path $Stage 'bin'
$okL = Test-Server $stageBin 'E:\tmp\stories260K.gguf' 8831 60
$ver = (Get-Item -LiteralPath (Join-Path $stageBin 'llama-server.exe')).Length
Say ("  llama-server.exe: {0} Б" -f $ver)
foreach ($n in @('strata.exe', 'strata-q36.exe', 'strata_kq.dll')) {
    $p = Join-Path $stageBin $n
    Say ("  {0,-18} {1}" -f $n, $(if (Test-Path -LiteralPath $p) { '{0} Б' -f (Get-Item -LiteralPath $p).Length } else { 'НЕТ' }))
}
foreach ($rel in @('kit\serve\server.py', 'kit\serve\web\index.html', 'kit\serve\chat_template.jinja',
                   'kit\tools\strata_tokenizer.py', 'kit\runtime\python\python.exe', 'kit\start.ps1', 'START.bat')) {
    Say ("  {0,-38} {1}" -f $rel, $(if (Test-Path -LiteralPath (Join-Path $Stage $rel)) { 'есть' } else { 'НЕТ' }))
}
$zip = Get-ChildItem -LiteralPath (Split-Path -Parent $Stage) -Filter '*.zip' -File -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($zip) { Say ("  архив: {0} ({1} Б)" -f $zip.FullName, $zip.Length) }
$vend = @(Get-ChildItem -LiteralPath (Join-Path $Stage 'kit\vendor') -Recurse -File -ErrorAction SilentlyContinue)
Say ("  kit\vendor: {0} файлов" -f $vend.Count)
Save-Log
if ($okL -and $vend.Count -gt 0) { exit 0 } else { exit 1 }
