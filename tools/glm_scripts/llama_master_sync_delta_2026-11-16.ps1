# Сводка дельты мержа для тела коммита (16.11): только числа из git, без памяти.
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$d = 'C:\Projects\Strata-3060Ti\llama-master'

Write-Host "=== 1. Агрегат по numstat (индекс против HEAD) ==="
$ns = @(git -C $d diff --cached --numstat HEAD)
$add = 0; $del = 0; $bin = 0
foreach ($l in $ns) {
    $f = ($l -split "`t")
    if ($f.Count -lt 3) { continue }
    if ($f[0] -eq '-') { $bin++; continue }
    $add += [int]$f[0]; $del += [int]$f[1]
}
Write-Host ("строк добавлено: {0}  удалено: {1}  бинарных: {2}  записей: {3}" -f $add, $del, $bin, $ns.Count)

Write-Host "`n=== 2. Счёт по классам изменений ==="
foreach ($k in 'A','M','D','R','C') {
    $n = @(git -C $d diff --cached -name-status --diff-filter=$k HEAD).Count
    Write-Host ("   {0}: {1}" -f $k, $n)
}

Write-Host "`n=== 3. Перемещение UI (tools/ui -> ui/apps/chat) ==="
Write-Host ("   записей R в numstat: " + (@($ns | Where-Object { $_ -match 'tools/ui => ui/apps/chat' }).Count))
Write-Host ("   файлов в ui/apps/chat после: " + (@(git -C $d ls-files 'ui/apps/chat/*').Count))
Write-Host ("   файлов в tools/ui после: " + (@(git -C $d ls-files 'tools/ui/*').Count))

Write-Host "`n=== 4. Что трогает сборку ноги (не UI/workflows) ==="
$core = @($ns | ForEach-Object { ($_ -split "`t")[-1] } |
    Where-Object { $_ -match '^(ggml/|src/|tests/|scripts/|CMakeLists|common/|examples/)' })
Write-Host ("   записей: " + $core.Count)
$core | Select-Object -First 60 | ForEach-Object { Write-Host ("   " + $_) }

Write-Host "`n=== 5. Живые workflow-файлы форка ==="
git -C $d ls-files '.github/workflows/*'

Write-Host "`n=== 6. Ключевые апстримные коммиты, влияющие на компиляцию ==="
git -C $d log --oneline --format='%h %s' 6b01a4767f8d3d0c416c410a49861333965c0982..refs/remotes/origin/master |
    Select-String -Pattern 'batch|deprecate|mmap|context|cuda|hip|upload' | ForEach-Object { Write-Host ("   " + $_.Line) }
