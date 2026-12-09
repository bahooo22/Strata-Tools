#Requires -Version 7.0
<#
.SYNOPSIS
    Решающий контроль падения 0xC0000005: носитель против модели (задача #361, шаг B).

.DESCRIPTION
    kit489 полным съёмом stderr опроверг прежний вывод «падение до загрузки модели»: последняя
    строка теперь «load_model: loading model '...'» на 46-53 мс, то есть процесс доходит до
    загрузки GGUF. Ни одна из 7 ног (--device none, --flash-attn off, --no-webui, комбинации,
    GGML_CUDA_GRAPH_NODES=1) не ожила. Значит различать надо не флаги, а пару «носитель x модель»:
      1 комплектный exe + крошечная CI-модель (повтор, полный stderr);
      2 master exe + та же модель - если жив, дефект в комплектной сборке, если мёртв - в модели;
      3 комплектный exe + другая GGUF - если жив, дефект в крошечной модели;
      4 заголовок GGUF обеих моделей по байтам (magic, версия, тензоры, metadata_kv) - битый или
        обрезанный вход обязан быть назван, а не принят за «дефект сборки».

    Коды возврата: 0 - причина локализована (есть живая пара при мёртвой контрольной);
    1 - все пары умирают одинаково; 2 - прогон не состоялся (нет носителя/моделей).
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$MasterBin = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [int]$PortStart = 8371,
    [int]$WaitSec = 45,
    [string]$WorkDir = 'E:\tmp\kit490',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit490-carrier-model.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit490-carrier-model.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit490-carrier-model.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Get-GgufHeader([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return 'нет файла' }
    $fs = [System.IO.File]::OpenRead($path)
    try {
        $buf = New-Object byte[] 24
        $n = $fs.Read($buf, 0, 24)
        if ($n -lt 24) { return ("файл короче 24 Б ({0} Б) - заголовок не прочитан" -f (Get-Item -LiteralPath $path).Length) }
        $magic = [System.Text.Encoding]::ASCII.GetString($buf, 0, 4)
        $ver = [BitConverter]::ToUInt32($buf, 4)
        $tensors = [BitConverter]::ToUInt64($buf, 8)
        $kv = [BitConverter]::ToUInt64($buf, 16)
        return ("magic={0} версия={1} тензоров={2} metadata_kv={3} размер={4} Б" -f $magic, $ver, $tensors, $kv, (Get-Item -LiteralPath $path).Length)
    } finally { $fs.Close() }
}
function Invoke-Leg([string]$label, [string]$bin, [string]$model, [int]$port) {
    $exe = Join-Path $bin 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { Say ("  {0}: НЕТ exe {1}" -f $label, $exe); return @{ Alive = $null; Code = $null } }
    $a = @('-m', $model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1', '--port', [string]$port, '--threads', '8')
    Say ''
    Say ("  {0}: {1}" -f $label, $bin)
    Say ("      модель: {0}" -f $model)
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($x in $a) { $psi.ArgumentList.Add($x) }
    $psi.WorkingDirectory = $bin
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $alive = $false
    while ($sw.Elapsed.TotalSeconds -lt $WaitSec) {
        if ($p.HasExited) { break }
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/props" -UseBasicParsing -TimeoutSec 3 -SkipHttpErrorCheck
            if ($r.StatusCode -eq 200) { $alive = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 400
    }
    if ($alive) {
        Say ("      ЖИВ через {0} с" -f [int]$sw.Elapsed.TotalSeconds)
        try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null
        return @{ Alive = $true; Code = $null }
    }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    $code = $p.ExitCode
    $e = $eT.Result; $o = $oT.Result
    $tail = @(($e -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 4) +
              ($o -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 2))
    Say ("      УМЕР через {0} с, код={1} (0x{2:X8})" -f [int]$sw.Elapsed.TotalSeconds, $code, $code)
    foreach ($l in $tail) { Say ("        | {0}" -f $l.Trim()) }
    Set-Content -LiteralPath (Join-Path $WorkDir ("leg-$label.err")) -Value $e -Encoding UTF8
    return @{ Alive = $false; Code = $code }
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Say '=== шаг 1: заголовки GGUF по байтам ==='
Say ("  CI-модель: {0}" -f (Get-GgufHeader $Model))
$alt = @()
foreach ($root in @('E:\tmp', 'C:\tmp', 'D:\')) {
    if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
    $alt += @(Get-ChildItem -LiteralPath $root -File -Filter '*.gguf' -ErrorAction SilentlyContinue |
              Where-Object { $_.FullName -ne $Model -and $_.Length -gt 1MB -and $_.Length -lt 3GB } |
              Select-Object -First 3)
}
if ($alt.Count -eq 0) { Say '  альтернативных GGUF не найдено в E:\tmp, C:\tmp, D:\ (верхний уровень)' }
foreach ($f in $alt) { Say ("  кандидат: {0} ({1} Б) - {2}" -f $f.FullName, $f.Length, (Get-GgufHeader $f.FullName)) }
if (-not (Test-Path -LiteralPath (Join-Path $KitBin 'llama-server.exe'))) { Say 'ОТКАЗ: нет комплектного exe'; Save-Log; exit 2 }

Say ''
Say '=== шаг 2: пары носитель x модель ==='
$r = @{}
$r['kit-ci'] = Invoke-Leg 'kit-ci' $KitBin $Model $PortStart
$r['master-ci'] = Invoke-Leg 'master-ci' $MasterBin $Model ($PortStart + 1)
if ($alt.Count) {
    $r['kit-alt'] = Invoke-Leg 'kit-alt' $KitBin $alt[0].FullName ($PortStart + 2)
    $r['master-alt'] = Invoke-Leg 'master-alt' $MasterBin $alt[0].FullName ($PortStart + 3)
}

Say ''
Say '=== сводка ==='
foreach ($k in $r.Keys) {
    $v = $r[$k]
    $state = if ($null -eq $v.Alive) { 'не мерялось' } elseif ($v.Alive) { 'ЖИВ' } else { "УМЕР код=$($v.Code)" }
    Say ("  {0,-12} {1}" -f $k, $state)
}
$kitCi = $r['kit-ci']; $mCi = $r['master-ci']
if ($kitCi.Alive -eq $false -and $mCi.Alive -eq $true) {
    Say 'ВЫВОД: master жив на той же модели, комплект мёртв - дефект в комплектной сборке (синк/патчи/ABI).'
    Save-Log; exit 0
}
if ($kitCi.Alive -eq $false -and $r.ContainsKey('kit-alt') -and $r['kit-alt'].Alive -eq $true) {
    Say 'ВЫВОД: комплект жив на другой модели - дефект в крошечной CI-модели, а не в сборке.'
    Save-Log; exit 0
}
if ($kitCi.Alive -eq $false -and $mCi.Alive -eq $false) {
    Say 'ВЫВОД: оба носителя мертвы на этой модели - общий знаменатель модель или окружение, не сборка.'
    Save-Log; exit 1
}
Say 'ВЫВОД: картина не различена однозначно - читать хвосты выше, мерить дальше.'
Save-Log
exit 1
