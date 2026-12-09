#Requires -Version 7.0
<#
.SYNOPSIS
    Мутации DLL-набора: что именно убивает комплектный llama-server (задача #361, шаг B).

.DESCRIPTION
    kit490: master жив на той же GGUF, комплект мёртв (0xC0000005 после «load_model: loading model»).
    kit491: гипотеза cublas ОПРОВЕРГНУТА мутацией в обе стороны (kit без cublas мёртв, master с
    посаженным cublas 13.5.1 жив). Остаются различия носителей:
      - strata_kq.dll (40 835 072 Б) есть в комплекте и отсутствует в master;
      - ggml-cuda.dll 144 585 728 Б (multi-arch 86;89;120) против 56 688 640 Б (arch 86);
      - коммит сборки 9eea01094 (build 12343) против a0039832b (build 12181).
    Мера мутирует DLL-набор в hardlink-зеркалах (оригиналы не изменяются, место не расходуется) и
    требует двустороннего доказательства: удаление виновника оживляет комплект, а посадка его в
    master убивает master. Без второй ноги вывод односторонний и фикс объявлять нельзя.

    Коды возврата: 0 - виновник найден и доказан в обе стороны; 1 - ни одна мутация не различила;
    2 - прогон не состоялся (нет носителей, контроли не воспроизвелись).
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$MasterBin = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$MirrorRoot = 'C:\tmp\kit492',
    [int]$PortStart = 8571,
    [int]$WaitSec = 45,
    [string]$WorkDir = 'E:\tmp\kit492',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit492-dll-mutation.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit492-dll-mutation.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit492-dll-mutation.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function New-Mirror([string]$src, [string]$dst) {
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    foreach ($f in @(Get-ChildItem -LiteralPath $src -File)) {
        New-Item -ItemType HardLink -Path (Join-Path $dst $f.Name) -Target $f.FullName -ErrorAction Stop | Out-Null
    }
}
function Remove-Link([string]$dir, [string]$name) {
    $p = Join-Path $dir $name
    if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force; return $true }
    return $false
}
function Add-LinkFrom([string]$dir, [string]$srcDir, [string]$name) {
    $src = Join-Path $srcDir $name
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { return "нет $name в $srcDir" }
    Remove-Link $dir $name | Out-Null
    New-Item -ItemType HardLink -Path (Join-Path $dir $name) -Target $src -ErrorAction Stop | Out-Null
    return 'заменён'
}
function Invoke-Leg([string]$label, [string]$bin, [int]$port) {
    $exe = Join-Path $bin 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { Say ("  {0,-30} НЕТ exe" -f $label); return $null }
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
        Say ("  {0,-30} ЖИВ через {1} с" -f $label, [int]$sw.Elapsed.TotalSeconds)
        try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null
        return $true
    }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    $code = $p.ExitCode
    $tail = @(($eT.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 2))
    Say ("  {0,-30} УМЕР через {1} с, код={2} (0x{3:X8})" -f $label, [int]$sw.Elapsed.TotalSeconds, $code, $code)
    foreach ($l in $tail) { Say ("      | {0}" -f $l.Trim()) }
    return $false
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
foreach ($p in @($KitBin, $MasterBin, $Model)) {
    if (-not (Test-Path -LiteralPath $p)) { Say "ОТКАЗ: нет входа $p"; Save-Log; exit 2 }
}
Say '=== контроли (обязаны воспроизвестись) ==='
$cKit = Join-Path $MirrorRoot 'c-kit'; $cMas = Join-Path $MirrorRoot 'c-master'
New-Mirror $KitBin $cKit; New-Mirror $MasterBin $cMas
$rCKit = Invoke-Leg 'контроль kit как есть' $cKit $PortStart
$rCMas = Invoke-Leg 'контроль master как есть' $cMas ($PortStart + 1)
if ($rCKit -ne $false -or $rCMas -ne $true) {
    Say 'ОТКАЗ: контроли не воспроизвелись (kit обязан умереть, master обязан быть живым)'; Save-Log; exit 2
}

Say ''
Say '=== мутации DLL-набора ==='
$legs = @()
$d = Join-Path $MirrorRoot 'm1-kit-no-kq'; New-Mirror $KitBin $d
Say ("  m1: удалён strata_kq.dll = {0}" -f (Remove-Link $d 'strata_kq.dll'))
$legs += @{ L = 'm1 kit без strata_kq'; D = $d }

$d = Join-Path $MirrorRoot 'm2-master-kq'; New-Mirror $MasterBin $d
Say ("  m2: посажен strata_kq.dll = {0}" -f (Add-LinkFrom $d $KitBin 'strata_kq.dll'))
$legs += @{ L = 'm2 master + strata_kq'; D = $d }

$d = Join-Path $MirrorRoot 'm3-kit-master-cuda'; New-Mirror $KitBin $d
Say ("  m3: ggml-cuda.dll от master = {0}" -f (Add-LinkFrom $d $MasterBin 'ggml-cuda.dll'))
$legs += @{ L = 'm3 kit с ggml-cuda master'; D = $d }

$d = Join-Path $MirrorRoot 'm4-kit-master-ggml'; New-Mirror $KitBin $d
foreach ($n in @('ggml.dll', 'ggml-base.dll', 'ggml-cpu.dll', 'ggml-cuda.dll')) {
    Say ("  m4: {0} от master = {1}" -f $n, (Add-LinkFrom $d $MasterBin $n))
}
$legs += @{ L = 'm4 kit со всем ggml master'; D = $d }

$d = Join-Path $MirrorRoot 'm5-kit-no-cuda'; New-Mirror $KitBin $d
Say ("  m5: удалён ggml-cuda.dll = {0}" -f (Remove-Link $d 'ggml-cuda.dll'))
$legs += @{ L = 'm5 kit без ggml-cuda'; D = $d }

$d = Join-Path $MirrorRoot 'm6-kit-master-llama'; New-Mirror $KitBin $d
foreach ($n in @('llama.dll', 'llama-common.dll', 'llama-server-impl.dll', 'mtmd.dll')) {
    Say ("  m6: {0} от master = {1}" -f $n, (Add-LinkFrom $d $MasterBin $n))
}
$legs += @{ L = 'm6 kit с llama-dll master'; D = $d }

Say ''
Say '=== ноги ==='
$res = @{}
$i = 2
foreach ($leg in $legs) {
    $res[$leg.L] = Invoke-Leg $leg.L $leg.D ($PortStart + $i)
    $i++
}

Say ''
Say '=== вердикт ==='
Say ("  контроль kit: УМЕР; контроль master: ЖИВ")
foreach ($k in $res.Keys) { Say ("  {0,-30} {1}" -f $k, $(if ($null -eq $res[$k]) { 'не мерялось' } elseif ($res[$k]) { 'ЖИВ' } else { 'УМЕР' })) }
$revived = @($res.Keys | Where-Object { $res[$_] -eq $true -and $_ -like 'm1 *' -or $res[$_] -eq $true -and $_ -like 'm3 *' -or $res[$_] -eq $true -and $_ -like 'm4 *' -or $res[$_] -eq $true -and $_ -like 'm5 *' -or $res[$_] -eq $true -and $_ -like 'm6 *' })
$killedMaster = @($res.Keys | Where-Object { $res[$_] -eq $false -and $_ -like 'm2 *' })
if ($revived.Count -and $killedMaster.Count) {
    Say ("ВЫВОД: виновник доказан в обе стороны - оживили: {0}; убили master: {1}." -f ($revived -join ', '), ($killedMaster -join ', '))
    Save-Log; exit 0
}
if ($revived.Count) {
    Say ("ВЫВОД: оживили комплект: {0} - но посадка в master не убила его, доказательство одностороннее." -f ($revived -join ', '))
    Save-Log; exit 1
}
Say 'ВЫВОД: ни одна мутация DLL-набора не ожила - причина в самом exe/коммите сборки, а не в наборе dll.'
Say '       Следующий носитель диагноза: пересборка из llama-kit HEAD (идёт) и дамп-стек.'
Save-Log
exit 1
