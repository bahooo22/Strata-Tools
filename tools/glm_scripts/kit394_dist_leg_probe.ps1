#Requires -Version 7.0
<#
.SYNOPSIS
    Тот же прогон на НАСТОЯЩЕЙ dist-раскладке: completeness-контроль предыдущих мер.

.DESCRIPTION
    kit390/kit392 меряли копию каталога сборки (E:\tmp\kit380-bin-all, 9 файлов). В dist, который
    уезжает пользователю, рядом лежат cublas64_13.dll и cublasLt64_13.dll (E:\tmp\kit379-forensics.verdict.txt:
    «только в dist»). Если падение 0xC0000005 снимается полным набором - предыдущие вердикты относились
    к неполной копии, а не к комплекту, и CI-гейт, построенный на копии, дал бы ложный красный.
    Три входа на dist: без модели (ожидание: жив), с крошечной моделью (база на копии: 0xC0000005),
    с той же моделью на -ngl 99 (GPU): различает «путь загрузки весов» и «путь CUDA-офлоада».
    Коды выхода: 0 - вывод дан, 1 - dist ведёт себя как копия (дефект настоящий).
#>
[CmdletBinding()]
param(
    [string]$Bin = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit\bin',
    [string]$Model = 'E:\tmp\stories260K.gguf',
    [string]$Out = 'E:\tmp\kit394-dist-leg.verdict.txt',
    [int]$WaitSec = 90
)
$ErrorActionPreference = 'Stop'

function Invoke-Case {
    param([string]$Label, [string[]]$Arguments, [int]$Port)
    $exe = Join-Path $Bin 'llama-server.exe'
    $errFile = "E:\tmp\kit394-$Label.err.txt"
    $outFile = "E:\tmp\kit394-$Label.out.txt"
    $r = [pscustomobject]@{ Label = $Label; Code = $null; Lines = 0; Tail = @(); Html = 'нет' }
    try {
        $p = Start-Process -FilePath $exe -ArgumentList $Arguments -WorkingDirectory $Bin `
            -RedirectStandardError $errFile -RedirectStandardOutput $outFile -PassThru -NoNewWindow
        if ($p.WaitForExit($WaitSec * 1000)) { $r.Code = $p.ExitCode }
        else {
            $r.Code = 'ALIVE'
            try {
                $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/" -TimeoutSec 10 -UseBasicParsing
                $props = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/props" -TimeoutSec 10
                $r.Html = "200 байт=$($resp.RawContentLength) n_ctx=$($props.n_ctx)"
            } catch { $r.Html = "отказ: $($_.Exception.Message)" }
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    } catch { $r.Code = "START FAILED: $($_.Exception.Message)" }
    if (Test-Path $errFile) {
        $l = @(Get-Content $errFile -ErrorAction SilentlyContinue)
        $r.Lines = $l.Count; $r.Tail = ($l | Select-Object -Last 3)
    }
    $r
}

$dll = @(Get-ChildItem $Bin -Filter *.dll -ErrorAction SilentlyContinue)
$sv = New-Object Text.StringBuilder
[void]$sv.AppendLine("dist-каталог: $Bin")
[void]$sv.AppendLine("файлов в каталоге: $((Get-ChildItem $Bin -File).Count)  dll: $($dll.Count)  байт dll: $(($dll | Measure-Object Length -Sum).Sum)")
[void]$sv.AppendLine("cublas рядом: $(if (Test-Path (Join-Path $Bin 'cublas64_13.dll')) { 'ДА' } else { 'НЕТ' })")
[void]$sv.AppendLine("база для сравнения - копия из 9 файлов: с моделью = -1073741819, без модели = ALIVE + HTML 200")
[void]$sv.AppendLine('')
$cases = @(
    Invoke-Case -Label 'nomodel' -Arguments @('--host', '127.0.0.1', '--port', '8151') -Port 8151
    Invoke-Case -Label 'ngl0' -Arguments @('-m', $Model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1', '--port', '8152', '--threads', '8') -Port 8152
    Invoke-Case -Label 'ngl99' -Arguments @('-m', $Model, '--ctx-size', '512', '-ngl', '99', '--host', '127.0.0.1', '--port', '8153', '--threads', '8') -Port 8153
)
foreach ($c in $cases) {
    [void]$sv.AppendLine("== $($c.Label) : код=$($c.Code) строк=$($c.Lines) html=$($c.Html)")
    foreach ($t in $c.Tail) { [void]$sv.AppendLine("    | $t") }
}
[void]$sv.AppendLine('')
$ngl0 = $cases | Where-Object { $_.Label -eq 'ngl0' }
if ($ngl0.Code -eq -1073741819) {
    [void]$sv.AppendLine('ВЫВОД: dist ведёт себя как копия - падение настоящее, дефект в бинарниках комплекта')
} elseif ($ngl0.Code -eq 'ALIVE') {
    [void]$sv.AppendLine('ВЫВОД: на полной dist-раскладке сервер ЖИВОЙ - предыдущие вердикты относились к неполной копии')
} else {
    [void]$sv.AppendLine("ВЫВОД: третий исход (код=$($ngl0.Code)) - разбирать по хвосту журнала выше")
}
$text = $sv.ToString()
Set-Content -LiteralPath $Out -Value $text -Encoding utf8
Write-Host $text
if ($ngl0.Code -eq -1073741819) { exit 1 } else { exit 0 }
