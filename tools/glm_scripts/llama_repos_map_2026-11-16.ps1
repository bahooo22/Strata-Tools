$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$root = 'C:\Projects\Strata-3060Ti'
foreach ($n in 'llama-kit','llama.cpp','llama-master','llama-3cf','llama-moecache','llama-pr','engine-upstream') {
    $d = Join-Path $root $n
    if (-not (Test-Path (Join-Path $d '.git'))) { Write-Host ("--- {0}: .git НЕТ" -f $n); continue }
    Write-Host ""
    Write-Host ("=== {0} ===" -f $n)
    git -C $d remote -v
    Write-Host ("HEAD: " + (git -C $d rev-parse --short HEAD) + "  ветка: " + (git -C $d rev-parse --abbrev-ref HEAD))
}
