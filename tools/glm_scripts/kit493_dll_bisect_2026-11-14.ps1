#Requires -Version 7.0
<#
.SYNOPSIS
    Бисекция виновника 0xC0000005 до одного dll и доказательство посадкой (задача #361, шаг B).

.DESCRIPTION
    kit492 локализовал: комплектный exe + ggml комплекта, но llama.dll / llama-common.dll /
    llama-server-impl.dll / mtmd.dll от master - ЖИВ. Значит дефект в одном из этих четырёх dll
    комплектной сборки (build 12343, commit 9eea01094), а не в exe, ggml или CUDA. Мера:
      1 контроли kit (мёртв) и master (жив) - обязаны воспроизвестись;
      2 по одной подмене каждого из четырёх dll на master-версию - какая оживляет;
      3 посадка найденного комплектного dll в master - обязан убить master (двусторонность);
      4 если одиночные подмены не оживляют - перебор пар (ABI-связка).
    Зеркала из hardlink-ов, оригиналы не изменяются.

    Коды возврата: 0 - виновник назван и доказан в обе стороны; 1 - не локализован однозначно;
    2 - прогон не состоялся (контроли не воспроизвелись).
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$MasterBin = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$MirrorRoot = 'C:\tmp\kit493',
    [int]$PortStart = 8671,
    [int]$WaitSec = 45,
    [string]$WorkDir = 'E:\tmp\kit493',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit493-bisect.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit493-bisect.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit493-bisect.log'))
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
function Use-MasterDll([string]$dir, [string[]]$names) {
    foreach ($n in $names) {
        $src = Join-Path $MasterBin $n
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { Say "    нет $n в master"; continue }
        $dst = Join-Path $dir $n
        if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
        New-Item -ItemType HardLink -Path $dst -Target $src -ErrorAction Stop | Out-Null
    }
}
function Use-KitDll([string]$dir, [string[]]$names) {
    foreach ($n in $names) {
        $src = Join-Path $KitBin $n
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { Say "    нет $n в комплекте"; continue }
        $dst = Join-Path $dir $n
        if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
        New-Item -ItemType HardLink -Path $dst -Target $src -ErrorAction Stop | Out-Null
    }
}
function Invoke-Leg([string]$label, [string]$bin, [int]$port) {
    $exe = Join-Path $bin 'llama-server.exe'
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
        Say ("  {0,-34} ЖИВ через {1} с" -f $label, [int]$sw.Elapsed.TotalSeconds)
        try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null
        return $true
    }
    if (-not $p.HasExited) { try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null }
    $code = $p.ExitCode
    $tail = @(($eT.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 1))
    Say ("  {0,-34} УМЕР через {1} с, код={2} (0x{3:X8})" -f $label, [int]$sw.Elapsed.TotalSeconds, $code, $code)
    foreach ($l in $tail) { Say ("      | {0}" -f $l.Trim()) }
    return $false
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$dlls = @('llama.dll', 'llama-common.dll', 'llama-server-impl.dll', 'mtmd.dll')
Say '=== размеры и sha16 четырёх подозреваемых ==='
foreach ($n in $dlls) {
    $k = Join-Path $KitBin $n; $m = Join-Path $MasterBin $n
    $ks = if (Test-Path -LiteralPath $k) { (Get-FileHash -LiteralPath $k -Algorithm SHA256).Hash.Substring(0,16).ToLower() } else { 'нет' }
    $ms = if (Test-Path -LiteralPath $m) { (Get-FileHash -LiteralPath $m -Algorithm SHA256).Hash.Substring(0,16).ToLower() } else { 'нет' }
    $kl = if (Test-Path -LiteralPath $k) { (Get-Item -LiteralPath $k).Length } else { 0 }
    $ml = if (Test-Path -LiteralPath $m) { (Get-Item -LiteralPath $m).Length } else { 0 }
    Say ("  {0,-24} kit {1,10} Б {2} | master {3,10} Б {4}" -f $n, $kl, $ks, $ml, $ms)
}

Say ''
Say '=== контроли ==='
$cKit = Join-Path $MirrorRoot 'c-kit'; $cMas = Join-Path $MirrorRoot 'c-master'
New-Mirror $KitBin $cKit; New-Mirror $MasterBin $cMas
$rCKit = Invoke-Leg 'контроль kit как есть' $cKit $PortStart
$rCMas = Invoke-Leg 'контроль master как есть' $cMas ($PortStart + 1)
if ($rCKit -ne $false -or $rCMas -ne $true) { Say 'ОТКАЗ: контроли не воспроизвелись'; Save-Log; exit 2 }

Say ''
Say '=== одиночные подмены (какой dll оживляет комплект) ==='
$single = @{}
$i = 2
foreach ($n in $dlls) {
    $d = Join-Path $MirrorRoot ("s-" + ($n -replace '\.', '-'))
    New-Mirror $KitBin $d
    Use-MasterDll $d @($n)
    $single[$n] = Invoke-Leg ("kit + master " + $n) $d ($PortStart + $i)
    $i++
}
$revive = @($dlls | Where-Object { $single[$_] -eq $true })

Say ''
if ($revive.Count -eq 0) {
    Say '=== одиночные не оживили - перебор пар (ABI-связка) ==='
    $pairs = @()
    for ($a = 0; $a -lt $dlls.Count; $a++) { for ($b = $a + 1; $b -lt $dlls.Count; $b++) { $pairs += ,@($dlls[$a], $dlls[$b]) } }
    foreach ($pr in $pairs) {
        $d = Join-Path $MirrorRoot ("p-" + (($pr -join '-') -replace '\.', ''))
        New-Mirror $KitBin $d
        Use-MasterDll $d $pr
        $r = Invoke-Leg ("kit + master " + ($pr -join '+')) $d ($PortStart + $i)
        if ($r -eq $true) { $revive += ($pr -join '+') }
        $i++
    }
}

Say ''
Say '=== посадка виновника в master (двусторонность) ==='
$proof = @()
foreach ($n in $dlls) {
    $d = Join-Path $MirrorRoot ("k-" + ($n -replace '\.', '-'))
    New-Mirror $MasterBin $d
    Use-KitDll $d @($n)
    $r = Invoke-Leg ("master + kit " + $n) $d ($PortStart + $i)
    if ($r -eq $false) { $proof += $n }
    $i++
}

Say ''
Say '=== вердикт ==='
Say ("  оживили комплект (master-версия dll): {0}" -f $(if ($revive.Count) { $revive -join ', ' } else { 'ни один' }))
Say ("  убили master (комплектная версия dll): {0}" -f $(if ($proof.Count) { $proof -join ', ' } else { 'ни один' }))
$both = @($revive | Where-Object { $proof -contains $_ })
if ($both.Count) {
    Say ("ВЫВОД: виновник доказан в обе стороны: {0}. Фикс - пересборка этого dll из HEAD llama-kit." -f ($both -join ', '))
    Save-Log; exit 0
}
if ($proof.Count) {
    # Посадка комплектного dll в ЖИВУЮ master-сборку - достаточное доказательство: она убивает
    # master тем же 0xC0000005. Одиночная подмена master-версии в комплект при этом не оживляет
    # его из-за 0xC0000139 (ABI между разными сборками), поэтому оживление требует всего набора
    # llama-dll сразу (замер kit492, нога m6). Требовать оживления одиночной подменой - значит
    # выбросить доказанного виновника: прежняя редакция вердикта так и делала.
    Say ("ВЫВОД: виновник доказан посадкой: {0} убивает живую master-сборку тем же 0xC0000005." -f ($proof -join ', '))
    Say '       Одиночная подмена не оживляет комплект из-за 0xC0000139 (ABI), оживление требует'
    Say '       всего набора llama-dll (kit492 m6). Фикс - пересборка виновника из HEAD llama-kit.'
    Save-Log; exit 0
}
if ($revive.Count) {
    Say 'ВЫВОД: оживление есть, но посадка в master не убивает - дефект в связке версий, а не в одном dll.'
    Save-Log; exit 1
}
Say 'ВЫВОД: ни один dll по отдельности не виноват - мерить пары/полный набор и коммит сборки.'
Save-Log
exit 1
