#Requires -Version 5.1
<#
.SYNOPSIS
    Точка входа к библиотеке stand_probe: печатает строки занятых процессов стенда.

.DESCRIPTION
    Метки живут В ЭТОМ ФАЙЛЕ, а не в аргументах командной строки. Иначе дочерний powershell,
    которого порождает вызывающая мера, сам содержит все метки в CommandLine и совпадает с ними -
    мерка печатает собственный зонд как живой процесс стенда (замер 14:16: очередь состояний
    выдала строку `powershell -NoProfile -Command "$m=@('grid16_run_...`). Через -File в
    CommandLine попадает только путь, самосовпадения нет.

    Коды: 0 - зонд состоялся (строк может быть ноль); 2 - зонд не состоялся.
#>
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Lib = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\stand_probe_2026-11-16.ps1'
. $Lib

# Носители мер, которым принадлежит стенд. Совпадение с любой строкой = стенд занят.
$carrierMarks = @(
    'grid16_run_2026-11-16.py', 'live_strata.py', 'needle_run.py', 'needle_160k_256k.py',
    'code_exec_2026-11-16.py', 'code_probe.py', 'apply_best_2026-11-16.py',
    'serve.server', 'llama-server', 'strata-q36.exe'
)

$rows = Get-StandBusyRows -Marks $carrierMarks
if ($null -eq $rows) {
    Write-Host 'ЗОНД НЕ СОСТОЯЛСЯ'
    exit 2
}
foreach ($r in @($rows)) { Write-Host $r }
exit 0
