# Перед пушем: кто сейчас держит стенд и чьи две непушнутые ветки.
# Только чтение процессов и git-метаданных; ни сборки, ни checkout.
# Запуск: pwsh -NoProfile -File prepush_state_2026-11-16_2325.ps1

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$Llama = 'C:\Projects\Strata-3060Ti\llama-master'

function G([string[]]$A) {
    $out = & git -C $Llama @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}

Write-Host '=== процессы стенда (правда ли идут прогоны) ==='
$all = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine }
$pat = 'queue_state|queue[0-9]|scheduler|grid[0-9]|live_(strata|llama)|serve\.server|strata-q36|llama-server|llama-app'
$busy = @($all | Where-Object { $_.CommandLine -match $pat })
Write-Host ("  подходящих процессов: {0}" -f $busy.Count)
foreach ($p in ($busy | Select-Object -First 25)) {
    $cl = ($p.CommandLine -replace '\s+', ' ')
    if ($cl.Length -gt 190) { $cl = $cl.Substring(0, 190) + '…' }
    Write-Host ("  pid {0} {1}: {2}" -f $p.ProcessId, $p.Name, $cl)
}

Write-Host ''
Write-Host '=== слушающие порты стенда ==='
$ports = 8081, 8082, 8095, 8841, 8842, 8843, 8844
foreach ($n in $ports) {
    $c = @(Get-NetTCPConnection -State Listen -LocalPort $n -ErrorAction SilentlyContinue)
    Write-Host ("  {0}: {1}" -f $n, $(if ($c.Count) { "ЗАНЯТ pid $($c[0].OwningProcess)" } else { 'свободен' }))
}

Write-Host ''
Write-Host '=== ветки, которых нет на форке: авторство и дата ==='
foreach ($b in 'fix-moe-cache-tune-room', 'sync1617-replay') {
    Write-Host "  --- $b ---"
    $cnt = (G @('rev-list', '--count', "refs/remotes/fork/master..refs/heads/$b")).Text
    Write-Host ("  коммитов сверх fork/master: {0}" -f $cnt)
    (G @('log', '--format=%h %an %ad %s', '--date=format:%d.%m %H:%M', "refs/remotes/fork/master..refs/heads/$b")).Lines |
        Select-Object -First 25 | ForEach-Object { Write-Host "    $_" }
    $authors = (G @('log', '--format=%an', "refs/remotes/fork/master..refs/heads/$b")).Lines |
        Group-Object | Sort-Object Count -Descending | ForEach-Object { "$($_.Name)×$($_.Count)" }
    Write-Host ("  авторы: {0}" -f ($authors -join ', '))
}

Write-Host ''
Write-Host '=== h2d-hooks-head: форк обогнал локальную (кто дописывал PR-ногу) ==='
$behind = (G @('rev-list', '--count', 'refs/heads/h2d-hooks-head..refs/remotes/fork/h2d-hooks-head')).Text
Write-Host ("  коммитов на форке, которых нет локально: {0}" -f $behind)
(G @('log', '--format=%h %an %ad %s', '--date=format:%d.%m %H:%M', 'refs/heads/h2d-hooks-head..refs/remotes/fork/h2d-hooks-head')).Lines |
    Select-Object -First 20 | ForEach-Object { Write-Host "    $_" }

Write-Host ''
Write-Host '=== свежие апстримные коммиты llama: тронуты ли НАШИ файлы ==='
$files = (G @('diff', '--name-only', '4303cd94a..refs/remotes/origin/master')).Lines | Where-Object { $_ }
$ours = (G @('diff', '--name-only', 'refs/remotes/origin/master..refs/heads/master')).Lines | Where-Object { $_ }
$both = @($files | Where-Object { $_ -in $ours })
Write-Host ("  файлов в дельте апстрима: {0}; из них совпадают с нашими: {1}" -f @($files).Count, $both.Count)
foreach ($f in $both) { Write-Host "    $f" }
