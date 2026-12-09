#Requires -Version 7.0
<#
.SYNOPSIS
    Шаг 2 плана 16.11 вторым циклом: полная сборка обоих движков носителем kit502 в НОВЫЕ каталоги.

.DESCRIPTION
    Ничего нового не изобретает: зовёт kit502_local_full_build_2026-11-14.ps1 штатными параметрами,
    только каталоги - sync1636-* (деревья sync1622-build-* заняты прогонами соседки, не трогать).
    Два режима: -PreflightOnly (сегодня, пока железо занято) проверяет входы и ничего не собирает;
    без флага - полный прогон (запускать только после сигнала «СВОБОДНО»).
    Коды: 0 - предполёт зелёный (или сборка удалась); 1 - сборка упала; 2 - входа нет, проверка
    не состоялась.
#>
[CmdletBinding()]
param([switch]$PreflightOnly,
      [switch]$Resume)  # возобновление прерванной попытки ЭТОГО цикла: непустые каталоги легальны,
                        # ninja инкрементален; пустые-не-было-не-значит-чисто - печатаем что принимаем
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

$Kit502 = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\kit502_local_full_build_2026-11-14.ps1'
$Params = @{
    StrataSrc      = 'C:\Projects\Strata-3060Ti\engine'
    LlamaSrc       = 'C:\Projects\Strata-3060Ti\llama-kit'
    GgmlDir        = 'C:\Projects\Strata-3060Ti\llama-3cf'
    Cuda           = 'F:\CUDA\cuda-13.3'
    CudaBin        = 'F:\CUDA\cuda-13.3-kit\bin'
    Vs             = 'f:\Program Files\Microsoft Visual Studio\18\Professional'
    StrataBuildDir = 'F:\tmp\sync1636-build-strata'
    LlamaBuildDir  = 'F:\tmp\sync1636-build-llama'
    Out            = 'F:\tmp\sync1636-dist'
    Stage          = 'F:\tmp\sync1636-stage\gpu-infer-kit'
    VendorStage    = 'E:\tmp\kit-vendor-test'
    Version        = '2026-11-16'
    Arch           = '86;89;120'
    WorkDir        = 'E:\tmp\sync1636'
    Store          = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session'
}

Write-Host '=== предполёт шага 2 (второй цикл) ==='
$fail = 0
$eng = git -C $Params.StrataSrc rev-parse --short HEAD
$kit = git -C $Params.LlamaSrc rev-parse --short HEAD
$ggml = git -C $Params.GgmlDir rev-parse --short HEAD
Write-Host "  кончики: engine=$eng llama-kit=$kit ggml-пин=$ggml (ждём предка 74da7cf82 /tip c5645b4a6 / 3cf03257f)"
# engine: плановый мерж 74da7cf82 обязан быть предком HEAD, равенство не требовать - поверх мержа
# законно лёг ритуальный фикс -TextGate (83ab1c4a3); тот же класс дефекта, что исправлен в sync1700.
git -C $Params.StrataSrc merge-base --is-ancestor 74da7cf82 HEAD 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host '  ОТКАЗ: engine не содержит плановый мерж 74da7cf82'; $fail++ }
if ($kit -ne 'c5645b4a6') { Write-Host '  ОТКАЗ: llama-kit не на кончике второго цикла'; $fail++ }
if ($ggml -ne '3cf03257f') { Write-Host '  ОТКАЗ: llama-3cf ушёл с пина комплекта'; $fail++ }
if (-not (Test-Path -LiteralPath $Kit502)) { Write-Host "  ОТКАЗ: нет носителя $Kit502"; $fail++ }
# kit502 на входе требует существования ВСЕХ каталогов, включая создаваемые, поэтому проверка
# одна: существующие пути - чистые ли, отсутствующие - штатный пробел (создадим перед прогоном).
$pathKeys = 'StrataSrc', 'LlamaSrc', 'GgmlDir', 'Cuda', 'CudaBin', 'Vs', 'StrataBuildDir',
            'LlamaBuildDir', 'Out', 'Stage', 'VendorStage', 'WorkDir'
foreach ($k in $pathKeys) {
    $d = $Params[$k]
    if (Test-Path -LiteralPath $d) {
        $has = @(Get-ChildItem -LiteralPath $d -Force -ErrorAction SilentlyContinue).Count
        if ($has -ne 0 -and $k -in 'StrataBuildDir', 'LlamaBuildDir', 'Out', 'Stage', 'WorkDir') {
            if ($Resume) {
                Write-Host "  RESUME: принимаю непустой каталог предыдущей прерванной попытки ($has записей): $d"
            } else {
                Write-Host "  ОТКАЗ: новый каталог непустой ($has записей), не перетираю: $d"; $fail++
            }
        }
    } else {
        Write-Host "  каталога ещё нет, создам перед прогоном: $d"
    }
}
$freeF = (Get-PSDrive F).Free / 1073741824  # PowerShell не знает литерала 1GiB, только KB/MB/GB
Write-Host ("  F: свободно {0:N1} ГиБ (первый цикл занял порядка 30 ГиБ на build+dist+stage)" -f $freeF)
if ($freeF -lt 45) { Write-Host '  ОТКАЗ: на F: меньше 45 ГиБ — места на новый комплект не хватит'; $fail++ }
foreach ($wt in 'C:\Projects\Strata-3060Ti\engine', 'C:\Projects\Strata-3060Ti\llama-kit') {
    $dirty = @(git -C $wt status --porcelain).Count
    if ($dirty -ne 0) { Write-Host "  ОТКАЗ: $wt грязно ($dirty записей)"; $fail++ }
}
if ($fail -ne 0) { Write-Host "ПРОВЕРКА НЕ СОСТОЯЛАСЬ: замечаний $fail"; exit 2 }
Write-Host 'предполёт зелёный'

if ($PreflightOnly) {
    Write-Host ''
    Write-Host 'режим -PreflightOnly: сборку НЕ начинаю; строка запуска для прогона после сигнала «СВОБОДНО»:'
    $argv = ($Params.GetEnumerator() | ForEach-Object { "-$($_.Key) '$($_.Value)'" }) -join ' '
    Write-Host "  pwsh -NoProfile -File `"$Kit502`" $argv"
    exit 0
}

Write-Host ''
Write-Host '=== прогон kit502 (шаг 2 полным ходом) ==='
foreach ($new in @($Params.StrataBuildDir, $Params.LlamaBuildDir, $Params.Out, $Params.Stage, $Params.WorkDir)) {
    New-Item -ItemType Directory -Force -Path $new | Out-Null
}
& $Kit502 @Params
$rc = $LASTEXITCODE
Write-Host "kit502 rc=$rc"
exit $rc
