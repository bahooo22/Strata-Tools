# =============================================================================
# sync15: приёмка локального прогона комплекта (sync14, тег syncNNNN) + офлайн-гейты.
# =============================================================================
# Что мерится и почему именно так:
#   * живость прогона определяется по командной строке процесса, а не по mtime лога
#     (буферизация канала врёт и уже стоила ложных выводов);
#   * свежесть носителей мерится против времени создания каталога мер - это и есть начало
#     прогона, поэтому «файл есть» не путается с «файл из прошлого вечера» (случай
#     strata.exe / strata_kq.dll датированных 10.11);
#   * гейты берутся ШТАТНЫМИ вызовами из kit-release.yml (строки 236-273) - копия меры live
#     только с теми же аргументами;
#   * если носителей нет или они несвежие - гейты НЕ гоняются, а печатается причина:
#     «проверка не состоялась» отличается от «находок нет».
# Запуск: pwsh -NoProfile -ExecutionPolicy Bypass -File sync15_accept_build_2026-11-17.ps1 [-Tag sync1715] [-NoGates]
#requires -Version 7.0
[CmdletBinding()]
param(
    [string] $Tag = 'sync1715',
    [switch] $NoGates
)

$ErrorActionPreference = 'Continue'
# Без этой строки вывод в перенаправленный файл идёт кодовой страницей консоли (cp866), и
# кириллица в логе приёмки нечитаема - ровно тот класс, что уже ловили на python-гейтах.
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$Root        = 'C:\Projects\Strata-3060Ti'
$Engine      = Join-Path $Root 'engine'
$Kit         = Join-Path $Root 'llama-kit'
$StrataBuild = Join-Path $Engine 'build-kit-portable'
$LlamaBuild  = Join-Path $Kit 'build-kit\bin'
$Measures    = Join-Path $Root "dist\gpu-infer-kit-$Tag"
$Console     = 'E:\tmp\sync14_run.out'
$CudaBin     = 'F:\CUDA\cuda-13.3\bin'
$Ci          = Join-Path $Engine 'packaging\kit\ci'

function Sec([string]$Text) {
    Write-Output ''
    Write-Output ('###### ' + $Text + ' ######')
}

function Age([System.IO.FileInfo]$f) {
    if ($null -eq $f) { return '<нет файла>' }
    '{0,12} Б  {1:dd.MM HH:mm:ss}' -f $f.Length, $f.LastWriteTime
}

function Get-Fi([string]$path) {
    if (Test-Path -LiteralPath $path) { Get-Item -LiteralPath $path } else { $null }
}

# ---------------------------------------------------------------- 1. живость
Sec '1. живость прогона и компиляции'
$runners = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'sync14_run_kit_build' })
Write-Output ("  sync14-процессов: {0}" -f $runners.Count)
foreach ($p in $runners) {
    Write-Output ("    PID {0} с {1:HH:mm:ss}" -f $p.ProcessId, $p.CreationDate)
}
$comp = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^(cl|link|nvcc|cicc|ptxas|ninja|cmake)\.exe$' })
Write-Output ("  идущая компиляция: {0} процессов" -f $comp.Count)
if ($comp.Count -gt 0) {
    $comp | Group-Object Name | ForEach-Object {
        Write-Output ("    {0} x{1}" -f $_.Name, $_.Count)
    }
}

# ------------------------------------------------------------- 2. консоль
Sec "2. консоль прогона ($Console)"
$cf = Get-Fi $Console
if ($null -eq $cf) {
    Write-Output '  файла консоли нет - прогон не запускался'
} else {
    $lines = @(Get-Content -LiteralPath $Console -ErrorAction SilentlyContinue)
    Write-Output ("  строк {0}, {1} Б, последняя запись {2:dd.MM HH:mm:ss}" -f
        $lines.Count, $cf.Length, $cf.LastWriteTime)
    Write-Output '  --- последние 25 строк ---'
    foreach ($l in ($lines | Select-Object -Last 25)) { Write-Output ('      ' + $l) }
}

# --------------------------------------------------------- 3. каталог мер
Sec "3. каталог мер ($Measures)"
$mf = Get-Fi $Measures
if ($null -eq $mf) {
    Write-Output '  каталога мер нет - прогон не дошёл до первой меры'
    $started = $null
} else {
    $started = $mf.CreationTime
    Write-Output ("  начало прогона (время создания каталога): {0:dd.MM HH:mm:ss}" -f $started)
    foreach ($f in (Get-ChildItem -LiteralPath $Measures -File -ErrorAction SilentlyContinue |
            Sort-Object Name)) {
        $mark = if ($started -and $f.LastWriteTime -ge $started.AddSeconds(-60)) { 'СВЕЖИЙ' } else { 'СТАРЫЙ' }
        Write-Output ("      {0,-34} {1,12} Б  {2:dd.MM HH:mm:ss}  {3}" -f
            $f.Name, $f.Length, $f.LastWriteTime, $mark)
    }
}

# ------------------------------------------------------------- 4. сами меры
Sec '4. скаляры из мер (build-measure / elf-proof)'
foreach ($name in @('build-measure.json', 'elf-proof.json',
        'build-measure.partial.json', 'elf-proof.partial.json')) {
    $p = Join-Path $Measures $name
    if (-not (Test-Path -LiteralPath $p)) { continue }
    Write-Output "  ${name}:"
    try {
        $j = Get-Content -LiteralPath $p -Raw | ConvertFrom-Json
    } catch {
        Write-Output ("    чтение не удалось: {0}" -f $_.Exception.Message)
        continue
    }
    foreach ($pe in $j.PSObject.Properties) {
        $v = $pe.Value
        if ($v -is [System.Management.Automation.PSCustomObject]) {
            $inner = @()
            foreach ($ip in $v.PSObject.Properties) {
                if ($ip.Value -is [System.Array] -or $ip.Value -is [System.Management.Automation.PSCustomObject]) {
                    $inner += ('{0}=[...]' -f $ip.Name)
                } else { $inner += ('{0}={1}' -f $ip.Name, $ip.Value) }
            }
            Write-Output ('    {0}: {1}' -f $pe.Name, ($inner -join ' '))
        } elseif ($v -is [System.Array]) {
            Write-Output ('    {0}: массив из {1}' -f $pe.Name, $v.Count)
        } else {
            Write-Output ('    {0}={1}' -f $pe.Name, $v)
        }
    }
}

# ------------------------------------------------------- 5. свежесть носителей
Sec '5. носители комплекта: размер и свежесть'
$carriers = [ordered]@{
    'strata-q36.exe'   = Join-Path $StrataBuild 'strata-q36.exe'
    'strata.exe'       = Join-Path $StrataBuild 'strata.exe'
    'strata_kq.dll'    = Join-Path $StrataBuild 'strata_kq.dll'
    'llama-server.exe' = Join-Path $LlamaBuild 'llama-server.exe'
    'ggml-base.dll'    = Join-Path $LlamaBuild 'ggml-base.dll'
    'ggml-cuda.dll'    = Join-Path $LlamaBuild 'ggml-cuda.dll'
    'llama.dll'        = Join-Path $LlamaBuild 'llama.dll'
}
$freshAll = $true
foreach ($k in $carriers.Keys) {
    $f = Get-Fi $carriers[$k]
    if ($null -eq $f) {
        Write-Output ("      {0,-17} <нет>" -f $k)
        $freshAll = $false
        continue
    }
    $mark = if ($null -ne $started -and $f.LastWriteTime -ge $started.AddSeconds(-60)) {
        'СВЕЖИЙ'
    } else { 'СТАРЫЙ' }
    if ($mark -eq 'СТАРЫЙ') { $freshAll = $false }
    Write-Output ("      {0,-17} {1}  {2}" -f $k, (Age $f), $mark)
}
# llama-server.exe в 10 752 Б - загрузчик, а не движок: отдельная мера, а не молчание.
$ls = Get-Fi $carriers['llama-server.exe']
if ($null -ne $ls) {
    Write-Output ("      llama-server.exe {0} Б -> {1}" -f $ls.Length,
        $(if ($ls.Length -lt 20000) { 'загрузчик (как в kit374-390), живая приёмка обязана его проверить' }
          else { 'полный бинарник' }))
}

# ------------------------------------------------------------------ 6. гейты
Sec '6. офлайн-гейты штатными мерками CI'
if ($NoGates) { Write-Output '  режим -NoGates: гейты не гонялись'; return }
if ($null -eq $started -or -not $freshAll) {
    Write-Output '  гейты НЕ гоняются: носители неполные или несвежие - проверка не состоялась'
    return
}

$py = 'python'
$pm = Join-Path $Ci 'patch_markers.py'
$kd = Join-Path $Ci 'kit_dll_deps.py'
$gateBad = @()

$runs = @(
    @{ name = 'patch_markers strata'
       args = @($pm, '--engine', 'strata', '--bin', $carriers['strata-q36.exe'],
                '--bin', $carriers['strata.exe'],
                '--out', (Join-Path $Measures 'markers-strata.json')) },
    @{ name = 'patch_markers llama'
       args = @($pm, '--engine', 'llama', '--bin', $carriers['ggml-base.dll'],
                '--bin', $carriers['ggml-cuda.dll'], '--bin', $carriers['llama.dll'],
                '--out', (Join-Path $Measures 'markers-llama.json')) }
)
foreach ($r in $runs) {
    Write-Output ("  --- {0}" -f $r.name)
    & $py @($r.args)
    $rc = $LASTEXITCODE
    Write-Output ("      rc({0})={1}" -f $r.name, $rc)
    if ($rc -ne 0) { $gateBad += $r.name }
}

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$dumpbin = $null
if (Test-Path -LiteralPath $vswhere) {
    $dumpbin = & $vswhere -latest -find '**\bin\Hostx64\x64\dumpbin.exe' | Select-Object -First 1
}
if (-not $dumpbin) {
    # Фолбэк - компилятор из кэша сборки: dumpbin лежит рядом с cl.exe.
    $cache = Join-Path $StrataBuild 'CMakeCache.txt'
    if (Test-Path -LiteralPath $cache) {
        $cxx = (Select-String -LiteralPath $cache -Pattern '^CMAKE_CXX_COMPILER:.*=(.*)$').Matches |
            ForEach-Object { $_.Groups[1].Value } | Select-Object -First 1
        if ($cxx) {
            $cand = Join-Path (Split-Path $cxx -Parent) 'dumpbin.exe'
            if (Test-Path -LiteralPath $cand) { $dumpbin = $cand }
        }
    }
}
if (-not $dumpbin) {
    Write-Output '  dumpbin.exe не найден (vswhere и кэш) - гейт зависимостей не состоялся'
    $gateBad += 'kit_dll_deps (нет dumpbin)'
} else {
    Write-Output ("  dumpbin: {0}" -f $dumpbin)
    $bins = @($carriers['strata-q36.exe'], $carriers['strata.exe'], $carriers['strata_kq.dll'],
        $carriers['llama-server.exe'], $carriers['ggml-cuda.dll'], $carriers['ggml-base.dll'],
        $carriers['llama.dll'])
    $a = @($kd)
    foreach ($b in $bins) { $a += @('--bin', $b) }
    $a += @('--dumpbin', $dumpbin, '--cuda-bin', $CudaBin, '--extra-dir', $LlamaBuild,
        '--out', (Join-Path $Measures 'runtime-deps.json'))
    Write-Output '  --- kit_dll_deps (7 носителей)'
    & $py @a
    $rc = $LASTEXITCODE
    Write-Output ("      rc(kit_dll_deps)={0}" -f $rc)
    if ($rc -ne 0) { $gateBad += 'kit_dll_deps' }
}

Sec '7. вердикт'
Write-Output ("  прогон жив: {0} | носители свежи и полны: {1}" -f ($runners.Count -gt 0), $freshAll)
if ($gateBad.Count -eq 0) { Write-Output '  гейты: все красные списки пусты' }
else { Write-Output ('  гейты упали: ' + ($gateBad -join ', ')) }
