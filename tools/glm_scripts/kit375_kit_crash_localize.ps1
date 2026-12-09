# Локализация 0xC0000005 у комплектного llama-server (следствие задачи 361).
# Три гипотезы разведены тремя прогонами на ОДНОЙ крошечной модели:
#   1) kit   + -lv 10                -> полный лог до падения (какая функция последняя)
#   2) kit   + -lv 10 --no-mmap      -> падение в mmap-читалке GGUF или нет
#   3) master+ -lv 10                -> контроль: та же команда на здоровом дереве
# Вердикт: 0 = найдено различие, позволяющее локализовать; 1 = различия нет; 2 = прогон не состоялся.
$ErrorActionPreference = 'Stop'
$kit  = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit\bin'
$master = 'C:\Projects\Strata-3060Ti\llama-master\build-master\bin'
$model = 'E:\tmp\stories260K.gguf'
$logd  = 'E:\tmp'

foreach ($d in @($kit, $master)) {
    if (-not (Test-Path -LiteralPath (Join-Path $d 'llama-server.exe'))) {
        Write-Host "[NOT MEASURED] нет $d\llama-server.exe"; exit 2
    }
}
if (-not (Test-Path -LiteralPath $model)) { Write-Host "[NOT MEASURED] нет $model"; exit 2 }
Write-Host "вход: kit=$((Get-Item (Join-Path $kit 'llama-server.exe')).Length) Б, master=$((Get-Item (Join-Path $master 'llama-server.exe')).Length) Б"
Write-Host "модель: $model байт=$((Get-Item $model).Length)"

function Invoke-Probe {
    param([string]$Dir, [string[]]$Extra, [string]$Tag, [int]$Port)
    $exe = Join-Path $Dir 'llama-server.exe'
    $outF = Join-Path $logd "kit375-$Tag.out.txt"
    $errF = Join-Path $logd "kit375-$Tag.err.txt"
    $rl = @('-m', $model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
            '--port', "$Port", '--threads', '8', '-lv', '10') + $Extra
    Write-Host ''
    Write-Host "== $Tag : $(Split-Path -Leaf $exe) $($rl -join ' ') =="
    $p = Start-Process -FilePath $exe -ArgumentList $rl -WorkingDirectory $Dir `
        -RedirectStandardOutput $outF -RedirectStandardError $errF -PassThru -WindowStyle Hidden
    if ($null -eq $p -or -not $p.Id) { Write-Host '  [NOT MEASURED] процесс не запущен'; return $null }
    if (-not $p.WaitForExit(180000)) {
        Write-Host '  ЖИВОЙ через 180 c (не умер)'
        try { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } catch {}
        $code = 'n/a (остановлен мерой)'
    } else {
        $code = $p.ExitCode
    }
    $err = @(Get-Content -LiteralPath $errF -ErrorAction SilentlyContinue)
    Write-Host "  код выхода: $code   строк stderr: $($err.Count)"
    Write-Host '  последние 12 строк stderr:'
    foreach ($l in ($err | Select-Object -Last 12)) { Write-Host "    | $l" }
    $tail = ($err | Select-Object -Last 40) -join "`n"
    $lastLine = if ($err.Count) { [string]$err[-1] } else { '' }
    return @{ tag = $Tag; code = $code; errLines = $err.Count; lastLine = $lastLine; tail = $tail }
}

$r1 = Invoke-Probe -Dir $kit -Extra @() -Tag 'kit-verbose' -Port 8111
$r2 = Invoke-Probe -Dir $kit -Extra @('--no-mmap') -Tag 'kit-nommap' -Port 8112
$r3 = Invoke-Probe -Dir $master -Extra @() -Tag 'master-verbose' -Port 8113

if ($null -eq $r1 -or $null -eq $r2 -or $null -eq $r3) {
    Write-Host ''
    Write-Host '[NOT MEASURED] один из прогонов не состоялся'
    exit 2
}

Write-Host ''
Write-Host '=== сводка ==='
foreach ($r in @($r1, $r2, $r3)) {
    Write-Host ("  {0,-16} код={1,-12} строк={2,-6} последняя: {3}" -f $r.tag, $r.code, $r.errLines, $r.lastLine.Substring(0, [Math]::Min(90, $r.lastLine.Length)))
}

# Мера различия: master обязан дойти дальше kit, иначе сравнивать нечего.
if ($r3.code -eq 0 -or $r3.code -eq 'n/a (остановлен мерой)') {
    Write-Host '  контроль OK: master не падал при загрузке этой модели'
} else {
    Write-Host "  [FAIL] контроль краснеет и на master (код=$($r3.code)) -> дефект НЕ в сборке комплекта"
    exit 1
}
if ($r1.code -eq $r2.code) {
    Write-Host '  различия нет: --no-mmap не меняет исход -> гипотеза про mmap-читалку отпадает'
    Write-Host 'НАХОДКА: локализация не получена'
    exit 1
}
Write-Host '  различие есть: --no-mmap меняет исход -> падение в mmap-пути чтения GGUF'
Write-Host 'ЛОКАЛИЗАЦИЯ ПОЛУЧЕНА'
exit 0
