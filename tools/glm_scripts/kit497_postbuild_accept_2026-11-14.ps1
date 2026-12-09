#Requires -Version 7.0
<#
.SYNOPSIS
    Послесборочная приёмка llama для комплекта: версия, две модели, подмена набора, HTTP (#361).

.DESCRIPTION
    Сборка llama после отката #26014 кладёт в bin согласованный набор. Подменять в комплекте
    поодиночке нельзя: смешивание сборок даёт 0xC0000139 (замер kit493). Скрипт делает всё одним
    прогоном и отказывает до подмены, если новый носитель не подтвердился:
      1 новый bin: состав файлов, --version (ожидается commit d9eed0832 - откат применён);
      2 прогон нового exe на крошечной CI-модели: падение/жив по факту выхода процесса;
      3 прогон на рабочей 15-ГБ модели: 25 с без выхода = падения нет;
      4 резервная копия текущих llama-файлов комплекта в E:\tmp\kit497-backup;
      5 подмена набора (exe + llama/ggml/mtmd dll) из нового bin в комплект; cublas и strata_kq
        остаются - они не из этой сборки;
      6 приёмка комплекта: --version, /props и / (HTML index) на живом сервере, честный rc.
    Подмена выполняется только после зелёных шагов 2 и 3 - иначе комплект не трогается.

    Коды возврата: 0 - подменено и принято; 1 - новый носитель не прошёл прогон (комплект не
    тронут); 2 - не состоялось (нет bin, нет файлов, нет модели).
#>
[CmdletBinding()]
param(
    [string]$NewBin = 'F:\tmp\kit487-build-llama\bin',
    [string]$StageBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$SmallModel = 'E:\tmp\stories260K.gguf',
    [string]$BigModel = 'D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf',
    [string]$BackupDir = 'E:\tmp\kit497-backup',
    [int]$Port = 8811,
    [string]$WorkDir = 'E:\tmp\kit497',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
$script:Failed = $false
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Fail([string]$why) { Say "ОТКАЗ: $why"; $script:Failed = $true }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit497-postbuild.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit497-postbuild.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit497-postbuild.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    }
}
function Start-Server([string]$bin, [string]$model, [int]$port, [int]$waitMs) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = (Join-Path $bin 'llama-server.exe')
    foreach ($x in @('-m', $model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
                     '--port', [string]$port, '--threads', '8')) { $psi.ArgumentList.Add($x) }
    $psi.WorkingDirectory = $bin
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    $exited = $p.WaitForExit($waitMs)
    return @{ P = $p; Exited = $exited; Out = $oT; Err = $eT; Port = $port }
}
function Stop-Server($s) {
    if ($s.Exited) { return $s.P.ExitCode }
    try { $s.P.Kill() } catch { }; $s.P.WaitForExit(5000) | Out-Null
    return $s.P.ExitCode
}
function Version-Of([string]$bin) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = (Join-Path $bin 'llama-server.exe')
    $psi.ArgumentList.Add('--version')
    $psi.WorkingDirectory = $bin
    $psi.UseShellExecute = $false; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $o = $p.StandardOutput.ReadToEndAsync(); $e = $p.StandardError.ReadToEndAsync()
    $p.WaitForExit(60000) | Out-Null
    $p.WaitForExit()
    return (($o.Result + "`n" + $e.Result) -split "`r?`n" | Where-Object { $_ -match 'version:' }) -join ' '
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
foreach ($p in @($NewBin, $StageBin)) { if (-not (Test-Path -LiteralPath $p -PathType Container)) { Say "ОТКАЗ: нет $p"; Save-Log; exit 2 } }
foreach ($p in @($SmallModel, $BigModel)) { if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { Say "ОТКАЗ: нет модели $p"; Save-Log; exit 2 } }

Say '=== шаг 1: новый носитель ==='
$newFiles = @(Get-ChildItem -LiteralPath $NewBin -File | Where-Object { $_.Extension -in '.exe', '.dll' } | Sort-Object Name)
Say ("  {0}: {1} файлов exe/dll" -f $NewBin, $newFiles.Count)
foreach ($f in $newFiles) { Say ("    {0,-28} {1,12} Б" -f $f.Name, $f.Length) }
foreach ($n in @('llama-server.exe', 'llama.dll', 'llama-server-impl.dll', 'llama-common.dll')) {
    if (-not (Test-Path -LiteralPath (Join-Path $NewBin $n))) { Say "ОТКАЗ: в новом bin нет $n - набор неполон, подменять нечем"; Save-Log; exit 2 }
}
$ver = Version-Of $NewBin
Say ("  --version: {0}" -f $ver)
if ($ver -notmatch 'd9eed0832') { Say '  ВНИМАНИЕ: в версии нет d9eed0832 - это не ожидаемая редакция (откат #26014)' }

Say ''
Say '=== шаг 2: новый exe на крошечной модели ==='
$s = Start-Server $NewBin $SmallModel $Port 30000
if ($s.Exited) {
    $s.P.WaitForExit()
    $code = $s.P.ExitCode
    Say ("  УМЕР, код={0} (0x{1:X8})" -f $code, $code)
    foreach ($l in @(($s.Err.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 3))) { Say ("    | {0}" -f $l.Trim()) }
    Fail 'новый носитель падает на крошечной модели - комплект НЕ подменяю'
} else {
    Say '  ЖИВ (процесс не вышел за 30 с)'
    [void](Stop-Server $s)
}

Say ''
if (-not $script:Failed) {
    Say '=== шаг 3: новый exe на рабочей 15-ГБ модели ==='
    $s2 = Start-Server $NewBin $BigModel ($Port + 1) 25000
    if ($s2.Exited) {
        $s2.P.WaitForExit()
        $code = $s2.P.ExitCode
        Say ("  УМЕР, код={0} (0x{1:X8})" -f $code, $code)
        foreach ($l in @(($s2.Err.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 3))) { Say ("    | {0}" -f $l.Trim()) }
        Fail 'новый носитель падает на рабочей модели - комплект НЕ подменяю'
    } else {
        Say '  ЖИВ (25 с без выхода)'
        [void](Stop-Server $s2)
    }
}
if ($script:Failed) { Save-Log; exit 1 }

Say ''
Say '=== шаг 4: резервная копия llama-файлов комплекта ==='
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$backed = 0
foreach ($f in $newFiles) {
    $src = Join-Path $StageBin $f.Name
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination (Join-Path $BackupDir $f.Name) -Force; $backed++ }
}
Say ("  сохранено файлов: {0} -> {1}" -f $backed, $BackupDir)

Say ''
Say '=== шаг 5: подмена набора в комплекте ==='
foreach ($f in $newFiles) {
    Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $StageBin $f.Name) -Force
}
Say ("  подменено файлов: {0} (exe + llama/ggml/mtmd dll; cublas и strata_kq не тронуты)" -f $newFiles.Count)
$stay = @(Get-ChildItem -LiteralPath $StageBin -File -Filter 'cublas*.dll')
Say ("  остались из прежнего набора: {0}" -f (($stay | ForEach-Object { $_.Name }) -join ', '))

Say ''
Say '=== шаг 6: приёмка комплекта ==='
Say ("  --version комплекта: {0}" -f (Version-Of $StageBin))
$s3 = Start-Server $StageBin $SmallModel ($Port + 2) 45000
$props = ''
$html = 0
$ok = $false
if (-not $s3.Exited) {
    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$($Port + 2)/props" -UseBasicParsing -TimeoutSec 3 -SkipHttpErrorCheck
            if ($r.StatusCode -eq 200) { $props = [string]$r.Content; $ok = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 400
    }
    if ($ok) {
        try {
            $h = Invoke-WebRequest -Uri "http://127.0.0.1:$($Port + 2)/" -UseBasicParsing -TimeoutSec 5 -SkipHttpErrorCheck
            $html = ([string]$h.Content).Length
            Say ("  HTTP /props=200, / = {0}, index.html упомянут: {1}" -f $html, (([string]$h.Content) -match 'html'))
        } catch { Say ("  /props ок, но / не снят: {0}" -f $_.Exception.Message) }
    } else { Say '  /props не ответил 200' }
    [void](Stop-Server $s3)
} else {
    $s3.P.WaitForExit()
    Say ("  УМЕР при приёмке, код={0} (0x{1:X8})" -f $s3.P.ExitCode, $s3.P.ExitCode)
    foreach ($l in @(($s3.Err.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 3))) { Say ("    | {0}" -f $l.Trim()) }
}
Save-Log
if ($ok) { exit 0 } else { exit 1 }
