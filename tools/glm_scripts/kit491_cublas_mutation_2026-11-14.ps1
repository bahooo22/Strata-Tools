#Requires -Version 7.0
<#
.SYNOPSIS
    Мутационный контроль cublas: причина 0xC0000005 комплектного llama-server (задача #361, шаг B).

.DESCRIPTION
    kit490 доказал: master жив на той же GGUF, комплект мёртв (0xC0000005 после «load_model:
    loading model»). Различие носителей: в bin master НЕТ cublas dll, а комплект несёт
    cublas64_13.dll / cublasLt64_13.dll версии 6,14,11,1351 (13.5.1), тогда как ggml-cuda.dll
    собран тулчейном CUDA 13.3. Гипотеза: AV при инициализации cublas из-за несовпадения версии.

    Мера проверяет её мутацией, а не рассуждением, и не трогает носитель приёмки: каталоги-зеркала
    собираются из hardlink-ов (место не расходуется, оригиналы не изменяются), затем
      1 комплект как есть        - обязан умереть (контроль);
      2 комплект БЕЗ cublas      - если ожил, cublas виноват;
      3 master как есть          - обязан быть живым (контроль);
      4 master + cublas 13.5.1   - если умер, находка воспроизведена посадкой (мутационный контроль).
    Без ноги 4 вывод «cublas виноват» был бы односторонним.

    Коды возврата: 0 - причина доказана мутацией в обе стороны; 1 - гипотеза не подтверждена;
    2 - прогон не состоялся (нет носителей, зеркала не собраны).
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$MasterBin = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$MirrorRoot = 'C:\tmp\kit491',
    [int]$PortStart = 8471,
    [int]$WaitSec = 45,
    [string]$WorkDir = 'E:\tmp\kit491',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit491-cublas-mutation.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit491-cublas-mutation.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit491-cublas-mutation.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function New-Mirror([string]$src, [string]$dst) {
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    $n = 0
    foreach ($f in @(Get-ChildItem -LiteralPath $src -File)) {
        New-Item -ItemType HardLink -Path (Join-Path $dst $f.Name) -Target $f.FullName -ErrorAction Stop | Out-Null
        $n++
    }
    return $n
}
function Invoke-Leg([string]$label, [string]$bin, [int]$port) {
    $exe = Join-Path $bin 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { Say ("  {0}: НЕТ exe" -f $label); return $null }
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($x in @('-m', $Model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
                     '--port', [string]$port, '--threads', '8')) { $psi.ArgumentList.Add($x) }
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
        Say ("  {0,-22} ЖИВ через {1} с" -f $label, [int]$sw.Elapsed.TotalSeconds)
        try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null
        return $true
    }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    $code = $p.ExitCode
    $tail = @(($eT.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 2))
    Say ("  {0,-22} УМЕР через {1} с, код={2} (0x{3:X8})" -f $label, [int]$sw.Elapsed.TotalSeconds, $code, $code)
    foreach ($l in $tail) { Say ("      | {0}" -f $l.Trim()) }
    return $false
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
foreach ($p in @($KitBin, $MasterBin, $Model)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "ОТКАЗ: нет входа $p"; Save-Log; exit 2 }
}
Say '=== шаг 1: где ещё лежит cublas (чем жив master) ==='
foreach ($root in @('C:\Windows\System32', (Join-Path $env:CUDA_PATH 'bin'), 'F:\CUDA\cuda-13.3\bin', $MasterBin, $KitBin)) {
    if (-not $root -or -not (Test-Path -LiteralPath $root -PathType Container)) { continue }
    $f = @(Get-ChildItem -LiteralPath $root -File -Filter 'cublas*64_*.dll' -ErrorAction SilentlyContinue)
    if ($f.Count -eq 0) { Say ("  {0}: cublas нет" -f $root); continue }
    foreach ($x in $f) { Say ("  {0}: {1} ({2} Б, версия {3})" -f $root, $x.Name, $x.Length, $x.VersionInfo.FileVersion) }
}

Say ''
Say '=== шаг 2: зеркала из hardlink-ов (оригиналы не изменяются) ==='
$mKit = Join-Path $MirrorRoot 'kit'
$mKitNo = Join-Path $MirrorRoot 'kit-nocublas'
$mMas = Join-Path $MirrorRoot 'master'
$mMasCu = Join-Path $MirrorRoot 'master-cublas'
$n1 = New-Mirror $KitBin $mKit
$n2 = New-Mirror $KitBin $mKitNo
$n3 = New-Mirror $MasterBin $mMas
$n4 = New-Mirror $MasterBin $mMasCu
Say ("  kit={0} файлов, kit-nocublas={1}, master={2}, master-cublas={3}" -f $n1, $n2, $n3, $n4)
$cu = @(Get-ChildItem -LiteralPath $mKitNo -File -Filter 'cublas*64_*.dll')
foreach ($x in $cu) { Remove-Item -LiteralPath $x.FullName -Force }
Say ("  из kit-nocublas удалено cublas-ссылок: {0}" -f $cu.Count)
$srcCu = @(Get-ChildItem -LiteralPath $KitBin -File -Filter 'cublas*64_*.dll')
foreach ($x in $srcCu) {
    New-Item -ItemType HardLink -Path (Join-Path $mMasCu $x.Name) -Target $x.FullName -ErrorAction Stop | Out-Null
}
Say ("  в master-cublas посажено cublas-ссылок: {0}" -f $srcCu.Count)
Say ("  контроль неизменности: stage cublas на месте = {0}" -f @(Get-ChildItem -LiteralPath $KitBin -File -Filter 'cublas*64_*.dll').Count)

Say ''
Say '=== шаг 3: четыре ноги ==='
$r = @{}
$r['kit-asis'] = Invoke-Leg 'kit как есть' $mKit $PortStart
$r['kit-nocublas'] = Invoke-Leg 'kit БЕЗ cublas' $mKitNo ($PortStart + 1)
$r['master-asis'] = Invoke-Leg 'master как есть' $mMas ($PortStart + 2)
$r['master-cublas'] = Invoke-Leg 'master + cublas 13.5.1' $mMasCu ($PortStart + 3)

Say ''
Say '=== вердикт ==='
foreach ($k in @('kit-asis', 'kit-nocublas', 'master-asis', 'master-cublas')) {
    $v = $r[$k]
    Say ("  {0,-16} {1}" -f $k, $(if ($null -eq $v) { 'не мерялось' } elseif ($v) { 'ЖИВ' } else { 'УМЕР' }))
}
$proof = ($r['kit-asis'] -eq $false) -and ($r['kit-nocublas'] -eq $true) -and
         ($r['master-asis'] -eq $true) -and ($r['master-cublas'] -eq $false)
if ($proof) {
    Say 'ВЫВОД: причина ДОКАЗАНА мутацией в обе стороны - cublas 13.5.1 рядом с ggml-cuda, собранным'
    Say '       CUDA 13.3, даёт 0xC0000005 при загрузке модели. Фикс: класть в комплект cublas той же'
    Say '       версии, что и тулчейн сборки, либо собирать тем тулчейном, чей cublas положен.'
    Save-Log; exit 0
}
if (($r['kit-asis'] -eq $false) -and ($r['kit-nocublas'] -eq $true)) {
    Say 'ВЫВОД: удаление cublas оживляет комплект, но посадка в master не убила его - причина шире'
    Say '       одной версии cublas (возможно, путь поиска dll). Мерить дальше, не объявлять фикс.'
    Save-Log; exit 1
}
Say 'ВЫВОД: гипотеза cublas НЕ подтверждена - картина иная, читать ноги выше.'
Save-Log
exit 1
