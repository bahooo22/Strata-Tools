# Форензика падения комплектного llama (0xC0000005): различает три причины.
#   A. dist несёт НЕ те dll, что сборка  -> дефект упаковки
#   B. сборка собрана из дерева, ушедшего вперёд/грязного -> дефект устаревшего артефакта
#   C. dll совпадают и дерево не менялось -> дефект в самом рецепте/дереве kit-all
# Вердикт: 0 = причина определена, 1 = dll совпадают, дерево не менялось (причина C),
# 2 = измерить не удалось.
$ErrorActionPreference = 'Stop'
$root = 'C:\Projects\Strata-3060Ti'
$dist = Join-Path $root 'dist\gpu-infer-kit\bin'
$kitBuild = Join-Path $root 'llama-kit\build-kit-cold\bin'
$masterBuild = Join-Path $root 'llama-master\build-master\bin'

foreach ($d in @($dist, $kitBuild, $masterBuild)) {
    if (-not (Test-Path -LiteralPath $d -PathType Container)) {
        Write-Host "[NOT MEASURED] нет каталога $d"; exit 2
    }
}

function Get-BinHashes([string]$Dir) {
    $h = [ordered]@{}
    foreach ($f in @(Get-ChildItem -LiteralPath $Dir -File -Filter '*.dll' | Sort-Object Name)) {
        $h[$f.Name] = @{ sha = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.Substring(0, 16)
                         bytes = $f.Length; mtime = $f.LastWriteTimeUtc.ToString('yyyy-MM-dd HH:mm') }
    }
    foreach ($f in @(Get-ChildItem -LiteralPath $Dir -File -Filter '*.exe' | Sort-Object Name)) {
        $h[$f.Name] = @{ sha = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.Substring(0, 16)
                         bytes = $f.Length; mtime = $f.LastWriteTimeUtc.ToString('yyyy-MM-dd HH:mm') }
    }
    return $h
}

Write-Host '=== набор файлов: dist против сборки kit ==='
$a = Get-BinHashes $dist
$b = Get-BinHashes $kitBuild
$c = Get-BinHashes $masterBuild
$onlyDist = @($a.Keys | Where-Object { -not $b.Contains($_) })
$onlyKit  = @($b.Keys | Where-Object { -not $a.Contains($_) })
Write-Host ("dist: {0} файлов, сборка kit: {1} файлов" -f $a.Count, $b.Count)
Write-Host ("только в dist: {0}   только в сборке: {1}" -f ($onlyDist -join ','), ($onlyKit -join ','))
$diff = @()
foreach ($k in @($a.Keys)) {
    if (-not $b.Contains($k)) { continue }
    if ($a[$k].sha -ne $b[$k].sha) { $diff += ("{0}: dist {1} ({2} Б, {3}) != build {4} ({5} Б, {6})" -f `
        $k, $a[$k].sha, $a[$k].bytes, $a[$k].mtime, $b[$k].sha, $b[$k].bytes, $b[$k].mtime) }
}
Write-Host ("файлов с РАЗНЫМ содержимым: {0}" -f $diff.Count)
foreach ($dline in $diff) { Write-Host "  $dline" }

Write-Host ''
Write-Host '=== общее для kit-сборки и master (что отличает мертвый bin от живого) ==='
foreach ($k in @($b.Keys | Sort-Object)) {
    if (-not $c.Contains($k)) { continue }
    $same = if ($b[$k].sha -eq $c[$k].sha) { 'IDA' } else { 'RAZLI' }
    Write-Host ("  {0,-24} kit {1,12} Б {2} | master {3,12} Б  {4}" -f $k, $b[$k].bytes, $b[$k].mtime, $c[$k].bytes, $same)
}

Write-Host ''
Write-Host '=== состояние деревьев и давность сборок ==='
foreach ($t in @(@{ n = 'llama-kit'; d = 'llama-kit'; b = $kitBuild },
                 @{ n = 'llama-master'; d = 'llama-master'; b = $masterBuild })) {
    $repo = Join-Path $root $t.d
    if (-not (Test-Path -LiteralPath (Join-Path $repo '.git'))) { Write-Host "  $($t.n): нет .git"; continue }
    $head = (& git -C $repo log -1 --format='%h %cI %s' 2>&1 | Out-String).Trim()
    $dirty = @(& git -C $repo status --porcelain 2>&1 | Where-Object { $_ })
    $newest = @(Get-ChildItem -LiteralPath $t.b -File -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1)
    $buildMtime = if ($newest.Count) { $newest[0].LastWriteTimeUtc.ToString('yyyy-MM-dd HH:mm') } else { '?' }
    Write-Host "  $($t.n): HEAD = $head"
    Write-Host "  $($t.n): грязных путей = $($dirty.Count),mtime последнего файла сборки = $buildMtime"
    if ($dirty.Count) {
        Write-Host "  $($t.n): первые 6 грязных:"
        foreach ($x in ($dirty | Select-Object -First 6)) { Write-Host "      $x" }
    }
}

Write-Host ''
if ($diff.Count -gt 0) {
    Write-Host 'ПРИЧИНА A: dist несёт dll, не совпадающие со сборкой - дефект упаковки'
    exit 0
}
if ($onlyDist.Count -gt 0) {
    Write-Host 'ПРИЧИНА A: в dist лишние/недостающие файлы относительно сборки - дефект состава'
    exit 0
}
Write-Host 'dll dist и сборки совпадают - остаётся сравнить дату HEAD с датой сборки (см. вывод выше)'
exit 1
