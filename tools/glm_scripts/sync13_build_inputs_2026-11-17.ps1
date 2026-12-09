# sync13: что нужно для запуска build_kit.ps1 и для CI-прогона: cuobjdump, каталог мер,
# видимость kit-all-sync на форке и входные параметры workflow.
param(
    [string] $Engine = 'C:\Projects\Strata-3060Ti\engine',
    [string] $Kit    = 'C:\Projects\Strata-3060Ti\llama-kit',
    [string] $CudaInCache = 'F:\CUDA\cuda-13.3'
)

function Sec([string]$T) { Write-Output ""; Write-Output "###### $T ######" }

Sec '1. cuobjdump: где он есть на машине'
$roots = @('F:\CUDA', 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA', 'C:\CUDA', 'E:\CUDA')
$found = @()
foreach ($r in $roots) {
    if (-not (Test-Path $r)) { continue }
    $found += @(Get-ChildItem -Path $r -Filter cuobjdump.exe -Recurse -Depth 3 -ErrorAction SilentlyContinue |
        Select-Object -First 6)
}
$cmd = Get-Command cuobjdump -ErrorAction SilentlyContinue
if ($cmd) { Write-Output "  в PATH: $($cmd.Source)" }
if ($found.Count -eq 0) { Write-Output "  рекурсивно не найдено ни одного (поиск по: $($roots -join ', '))" }
foreach ($f in ($found | Sort-Object FullName -Unique)) {
    Write-Output ("      {0}  {1} Б  {2}" -f $f.FullName, $f.Length, $f.LastWriteTime.ToString('dd.MM'))
}
Write-Output "  nvcc в -Cuda из кэша: $([bool](Test-Path (Join-Path $CudaInCache 'bin\nvcc.exe')))"
foreach ($d in @('F:\CUDA\cuda-13.3-kit','F:\CUDA\cuda-13.3')) {
    if (Test-Path $d) {
        Write-Output "  $d : nvcc=$([bool](Test-Path "$d\bin\nvcc.exe")) cuobjdump=$([bool](Test-Path "$d\bin\cuobjdump.exe")) cublas=$([bool](Test-Path "$d\bin\cublas64_13.dll"))"
    } else { Write-Output "  $d : нет" }
}

Sec '2. каталог мер dist: как принято называть прогоны'
foreach ($d in @('C:\Projects\Strata-3060Ti\dist')) {
    if (-not (Test-Path $d)) { Write-Output "  $d : нет"; continue }
    $items = @(Get-ChildItem -Path $d -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
    Write-Output "  $d : записей $($items.Count), последние 12:"
    foreach ($i in $items | Select-Object -First 12) {
        $kind = if ($i.PSIsContainer) { 'DIR ' } else { 'файл' }
        Write-Output ("      {0} {1,-44} {2,12} Б  {3}" -f $kind, $i.Name, $i.Length, $i.LastWriteTime.ToString('dd.MM HH:mm'))
    }
}

Sec '3. видимость kit-all-sync на форке и удалённые реп'
foreach ($p in @($Kit, $Engine)) {
    Write-Output "  [$p]"
    $o = & git -C $p remote -v 2>&1
    (@($o -split "`n" | Where-Object { "$_".Trim() -ne '' })) | ForEach-Object { "      $_" }
    $b = & git -C $p branch -r --contains HEAD 2>&1
    $bl = @($b -split "`n" | Where-Object { "$_".Trim() -ne '' })
    Write-Output "      HEAD c5645b4a6 виден в: $($bl.Count) ref: $(($bl | Select-Object -First 4) -join ' , ')"
}
$o = & git -C $Engine log -1 --format='%h %s' 2>&1
Write-Output "  engine HEAD: $o"

Sec '4. workflow комплекта: триггеры и inputs'
$f = Join-Path $Engine '.github/workflows/kit-build.yml'
if (Test-Path $f) {
    $l = @(Get-Content -LiteralPath $f -Encoding UTF8)
    Write-Output "  $f : $($l.Count) строк"
    $inRange = $false
    for ($i = 0; $i -lt $l.Count; $i++) {
        $t = $l[$i]
        if ($t -match '^(on|name|run-name):') { Write-Output "      $($i+1): $($t.Trim())" }
        if ($t -match '^\s*(workflow_dispatch|repository_dispatch|pull_request|push):') { Write-Output "      $($i+1): $($t.Trim())" }
        if ($t -match '^\s{2}inputs:') { $inRange = $true }
        elseif ($inRange -and $t -match '^\s{4}([a-zA-Z0-9_-]+):') { Write-Output "      input $($i+1): $($matches[1]) = $(($l[$i+1..[Math]::Min($i+3,$l.Count-1)] | Where-Object { $_ -match 'default' } | Select-Object -First 1) -replace '\s+',' ')" }
        elseif ($inRange -and $t -match "^\s{2}\w") { $inRange = $false }
    }
}
