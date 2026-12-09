#Requires -Version 7.0
<#
.SYNOPSIS
    Пункт A плана #361, часть 2: инвентарь носителя llama-server и повторный прогон меры kit478.

.DESCRIPTION
    Обёртка kit479 вскрыла два факта, которые надо мерить, а не предполагать:
      - llama-server.exe в дереве приёмки весит 10 752 Б (это загрузчик, реализация в
        llama-server-impl.dll), поэтому «exe умер» может означать рассогласование пары exe/dll;
      - съём --help в мере kit478 давал ложное «0 строк (rc=)» из-за индексации hashtable по [0].
    Скрипт снимает: состав каждого bin-каталога (имя/размер/sha256 для exe и impl.dll, описание
    версии), живой --help и --version каждого exe, сверку носителя приёмки с эталонами по sha256,
    затем повторяет обёртку kit479 и печатает её вердикт.

    Коды возврата: 0 - инвентарь снят и вердикт меры получен; 2 - не состоялось (нет ни одного
    каталога-кандидата, нет exe, съём --help пуст у всех).
#>
[CmdletBinding()]
param(
    [string]$StageBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string[]]$OtherBin = @('E:\tmp\kit380-bin-all',
                            'C:\Projects\Strata-3060Ti\llama-kit\build-kit\bin',
                            'C:\Projects\Strata-3060Ti\llama-master\build-master\bin'),
    [string]$Wrapper = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit479_probe_run_2026-11-14.ps1',
    [string]$WorkDir = 'E:\tmp\kit480',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit480-inventory.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            $dst = Join-Path $Store 'kit480-inventory.log'
            Set-Content -LiteralPath $dst -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f $dst)
        } catch { Say ("  копия в хранилище НЕ записана: {0}" -f $_.Exception.Message) }
    } else { Say ("  хранилище недоступно ({0})" -f $Store) }
}
function Invoke-Capture([string]$exe, [string[]]$argv, [int]$timeoutMs) {
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $exe
    foreach ($a in $argv) { $psi.ArgumentList.Add($a) }
    $psi.WorkingDirectory = (Split-Path -Parent $exe)
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $p = [System.Diagnostics.Process]::Start($psi)
    $oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
    if (-not $p.WaitForExit($timeoutMs)) { try { $p.Kill() } catch { }; return @{ Rc = -99; Out = $oT.Result; Err = 'таймаут' } }
    $p.WaitForExit()
    return @{ Rc = $p.ExitCode; Out = $oT.Result; Err = $eT.Result }
}
function Get-Sha([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return 'нет' }
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.Substring(0, 16).ToLower()
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Say '=== шаг 1: состав bin-каталогов ==='
$dirs = @($StageBin) + $OtherBin
$seen = @{}
foreach ($d in $dirs) {
    Say ''
    if (-not (Test-Path -LiteralPath $d -PathType Container)) { Say ("  {0}: НЕТ каталога" -f $d); continue }
    $files = @(Get-ChildItem -LiteralPath $d -File | Sort-Object Name)
    $bytes = ($files | Measure-Object -Property Length -Sum).Sum
    Say ("  {0}: {1} файлов / {2} Б" -f $d, $files.Count, $bytes)
    foreach ($f in $files) {
        if ($f.Extension -notin '.exe', '.dll') { continue }
        $vi = $f.VersionInfo
        Say ("      {0,-34} {1,12} Б  sha16={2}  {3}" -f $f.Name, $f.Length, (Get-Sha $f.FullName), $vi.FileDescription)
        if ($f.Name -eq 'llama-server.exe') {
            Say ("          OriginalFilename={0}; ProductVersion={1}; FileVersion={2}" -f `
                $vi.OriginalFilename, $vi.ProductVersion, $vi.FileVersion)
            $seen[$d] = @{ Sha = (Get-Sha $f.FullName); Size = $f.Length }
        }
    }
    $names = @($files | ForEach-Object { $_.Name })
    Say ("      dll всего: {0}" -f @($names | Where-Object { $_ -like '*.dll' }).Count)
}

Say ''
Say '=== шаг 2: живой --help и --version каждого llama-server.exe ==='
$helpOk = 0
foreach ($d in $dirs) {
    $exe = Join-Path $d 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
    Say ''
    Say ("  {0}" -f $exe)
    foreach ($arg in @('--help', '--version')) {
        $r = Invoke-Capture $exe @($arg) 60000
        $lines = @($r.Out -split "`r?`n" | Where-Object { $_ -ne '' })
        $errl = @($r.Err -split "`r?`n" | Where-Object { $_ -ne '' })
        $mm = @($lines | Where-Object { $_ -match 'mmap' })
        Say ("    {0}: rc={1}, строк={2}, stderr={3} Б, строк с mmap={4}" -f $arg, $r.Rc, $lines.Count, $r.Err.Length, $mm.Count)
        if ($arg -eq '--help' -and $lines.Count -gt 0) { $helpOk++ }
        foreach ($l in @($lines | Select-Object -First 2)) { Say ("        | {0}" -f $l.Trim()) }
        foreach ($l in @($errl | Select-Object -First 2)) { Say ("        ! {0}" -f $l.Trim()) }
        if ($arg -eq '--help') {
            foreach ($l in $mm) { Say ("        mmap| {0}" -f $l.Trim()) }
            Set-Content -LiteralPath (Join-Path $WorkDir ("help-" + ($d -replace '[^A-Za-z0-9]', '_') + ".out")) -Value $r.Out -Encoding UTF8
        }
    }
}
if ($helpOk -eq 0) { Say ''; Say 'ОТКАЗ: ни один exe не отдал --help - съём не состоялся'; Save-Log; exit 2 }

Say ''
Say '=== шаг 3: сверка носителя приёмки с эталонами по sha256 ==='
if (-not $seen.ContainsKey($StageBin)) { Say '  носитель приёмки не снят - сверять нечем' }
else {
    $s = $seen[$StageBin]
    Say ("  приёмка: {0} Б, sha16={1}" -f $s.Size, $s.Sha)
    foreach ($d in $OtherBin) {
        if (-not $seen.ContainsKey($d)) { Say ("  {0}: не снят" -f $d); continue }
        $o = $seen[$d]
        $verdict = if ($o.Sha -eq $s.Sha) { 'СОВПАЛ' } else { 'РАЗОШЁЛСЯ' }
        Say ("  {0}: {1} Б, sha16={2} -> {3}" -f $d, $o.Size, $o.Sha, $verdict)
    }
}

Say ''
Say '=== шаг 4: повторный прогон обёртки kit479 (мера после фикса съёма) ==='
$pwshExe = (Get-Process -Id $PID).Path
$w = Invoke-Capture $pwshExe @('-NoProfile', '-NonInteractive', '-File', $Wrapper) 600000
$wl = @($w.Out -split "`r?`n" | Where-Object { $_ -ne '' })
Say ("  rc обёртки={0}; строк={1}" -f $w.Rc, $wl.Count)
foreach ($l in @($wl | Select-Object -Last 22)) { Say ("    | {0}" -f $l.Trim()) }
Save-Log
exit $(if ($w.Rc -eq 0) { 0 } else { 2 })
