#Requires -Version 7.0
<#
.SYNOPSIS
    Падает ли комплектный llama-server на большой рабочей GGUF (#361, шаг B).

.DESCRIPTION
    kit489/490 различали «умер/жив» по готовности /props, что на гигабайтной модели означало бы
    ложное «умер» по таймауту загрузки. Эта мера смотрит только на сам процесс: если он за N секунд
    не вышел, падения нет. Причина проверки: апстримный 9d340ec34 «Windows unbuffered model load
    (#26014)» переписал src/llama-mmap.cpp (+300/-35) до падающей сборки и после неё эти файлы не
    менялись - значит пересборка из HEAD этот код не тронет, и надо отделить дефект сборки от
    реакции unbuffered-чтения на конкретный файл (крошечная CI-модель 1 185 376 Б не кратна 4096).

    Коды возврата: 0 - процесс жив (падения нет); 1 - умер (печатается код); 2 - не состоялось.
#>
[CmdletBinding()]
param(
    [string]$KitBin = 'C:\tmp\kit477\stage\gpu-infer-kit\bin',
    [string]$Model = 'D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf',
    [int]$WaitSec = 25,
    [int]$Port = 8791,
    [string]$WorkDir = 'E:\tmp\kit496',
    [string]$Store = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session'
)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$script:Log = New-Object System.Collections.Generic.List[string]
function Say([string]$t) { Write-Host $t; $script:Log.Add($t) }
function Save-Log {
    $txt = ($script:Log -join "`r`n") + "`r`n"
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
    $local = Join-Path $WorkDir 'kit496-big-model.log'
    Set-Content -LiteralPath $local -Value $txt -Encoding UTF8
    Say ("  лог: {0} ({1} Б)" -f $local, (Get-Item -LiteralPath $local).Length)
    if (Test-Path -LiteralPath $Store -PathType Container) {
        try {
            Set-Content -LiteralPath (Join-Path $Store 'kit496-big-model.log') -Value $txt -Encoding UTF8 -ErrorAction Stop
            Say ("  копия в хранилище: {0}" -f (Join-Path $Store 'kit496-big-model.log'))
        } catch { Say ("  копия НЕ записана: {0}" -f $_.Exception.Message) }
    }
}
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$exe = Join-Path $KitBin 'llama-server.exe'
foreach ($p in @($exe, $Model)) { if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { Say "ОТКАЗ: нет $p"; Save-Log; exit 2 } }
$sz = (Get-Item -LiteralPath $Model).Length
Say ("носитель: {0} ({1} Б)" -f $exe, (Get-Item -LiteralPath $exe).Length)
Say ("модель:   {0} ({1} Б, кратно 4096: {2})" -f $Model, $sz, ($sz % 4096 -eq 0))
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $exe
foreach ($x in @('-m', $Model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
                 '--port', [string]$Port, '--threads', '8')) { $psi.ArgumentList.Add($x) }
$psi.WorkingDirectory = $KitBin
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
$psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
$p = [System.Diagnostics.Process]::Start($psi)
$oT = $p.StandardOutput.ReadToEndAsync(); $eT = $p.StandardError.ReadToEndAsync()
$exited = $p.WaitForExit($WaitSec * 1000)
if (-not $exited) {
    Say ("ЖИВ через {0} с (процесс не вышел) - падения при загрузке этой модели НЕТ" -f $WaitSec)
    try { $p.Kill() } catch { }; $p.WaitForExit(5000) | Out-Null
    Save-Log; exit 0
}
$code = $p.ExitCode
Say ("УМЕР через <={0} с, код={1} (0x{2:X8})" -f $WaitSec, $code, $code)
$tail = @(($eT.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 4) +
          ($oT.Result -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last 2))
foreach ($l in $tail) { Say ("  | {0}" -f $l.Trim()) }
Save-Log
exit 1
