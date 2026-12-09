$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$root = 'C:\Projects\Strata-3060Ti'

Write-Host "=== 1. Головки деревьев комплекта и их плановые пины ==="
$rows = @(
    @{n='engine';        head='main';            pin='c77572806'; what='engine main <- upstream/main'},
    @{n='llama-kit';     head='kit-all-sync';    pin='6b01a4767'; what='leg kit-all-sync <- origin/master'},
    @{n='llama-master';  head='master';          pin='4303cd94a'; what='fork master <- origin/master (сегодня)'},
    @{n='llama-3cf';     head='(detached)';      pin='3cf03257f'; what='GgmlDir для сборки Страты'})
foreach ($r in $rows) {
    $d = Join-Path $root $r.n
    $h = git -C $d rev-parse --short HEAD
    $br = git -C $d rev-parse --abbrev-ref HEAD
    $dirty = @(git -C $d status --porcelain).Count
    $mh = git -C $d rev-parse -q --verify MERGE_HEAD
    Write-Host ("{0,-13} HEAD {1}  ветка {2,-14} грязных {3,-3} мерж-состояние: {4}" -f $r.n, $h, $br, $dirty, $(if ($mh) { "ЕСТЬ $mh" } else { 'нет' }))
    $pinSha = git -C $d rev-parse --short $r.pin 2>&1
    git -C $d merge-base --is-ancestor $r.pin HEAD 2>&1
    Write-Host ("    плановый пин {0} -> {1} ; предок HEAD: rc={2}" -f $r.pin, $pinSha, $LASTEXITCODE)
}

Write-Host "`n=== 2. Готовые носители сборки: время и размер бинарников ==="
foreach ($p in @(
    "$root\engine\build-kit\strata-q36.exe",
    "$root\engine\build-kit\strata.exe",
    "$root\engine\build-kit\strata_kq.dll",
    "$root\engine\build\strata-q36.exe",
    "$root\llama-kit\build-kit\bin\llama-server.exe",
    "$root\llama-kit\build-kit\bin\ggml-cuda.dll",
    "$root\llama-kit\build-kit\bin\llama.dll",
    'F:\tmp\sync1622-build-strata\strata-q36.exe',
    'F:\tmp\kit487-build-llama\bin\llama-server.exe',
    'F:\tmp\sync1636-build-strata\strata-q36.exe')) {
    if (Test-Path $p) {
        $i = Get-Item $p
        Write-Host ("{0:yyyy-MM-dd HH:mm:ss}  {1,12:N0} Б  {2}" -f $i.LastWriteTime, $i.Length, $p)
    } else { Write-Host ("   НЕТ: " + $p) }
}

Write-Host "`n=== 3. Что говорит About/Commit в живых бинарниках (llama-нога) ==="
foreach ($p in @("$root\llama-kit\build-kit\bin\llama-server.exe", 'F:\tmp\kit487-build-llama\bin\llama-server.exe')) {
    if (Test-Path $p) {
        $out = & $p --version 2>&1 | Select-Object -First 4
        Write-Host ("--- " + $p)
        $out | ForEach-Object { Write-Host ("    " + $_) }
    }
}
