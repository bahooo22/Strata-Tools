param([switch]$WithFetch)
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$d = 'C:\Projects\Strata-3060Ti\llama-master'

Write-Host "=== 0. Время снимка и ссылки до fetch ==="
(Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
git -C $d rev-parse --short fork/master origin/master master 2>&1

if ($WithFetch) {
    Write-Host "`n=== 1. fetch fork и origin (только refs, дерево не трогаю) ==="
    git -C $d fetch fork master:refs/remotes/fork/master --prune 2>&1
    git -C $d fetch origin master:refs/remotes/origin/master --prune 2>&1
    Write-Host ("rc(fork)={0} rc(origin)={1}" -f $LASTEXITCODE, '')
}

Write-Host "`n=== 2. Головки после fetch ==="
git -C $d rev-parse --short refs/remotes/fork/master refs/remotes/origin/master 2>&1
Write-Host ("merge-base: " + (git -C $d merge-base refs/remotes/fork/master refs/remotes/origin/master))

Write-Host "`n=== 3. Счётцы (ожидаем 53 ahead / 20 behind) ==="
Write-Host ("ahead (fork-only): " + (git -C $d rev-list --count refs/remotes/origin/master..refs/remotes/fork/master))
Write-Host ("behind (origin-only): " + (git -C $d rev-list --count refs/remotes/fork/master..refs/remotes/origin/master))

Write-Host "`n=== 4. ЧТО именно в этих 53 коммитах: файлы и авторы ==="
git -C $d log --format='%h|%an|%ad|%s' --date=format:'%m-%d %H:%M' refs/remotes/origin/master..refs/remotes/fork/master 2>&1 | Select-Object -First 60
Write-Host ("--- уникальные авторы: ")
git -C $d log --format='%an' refs/remotes/origin/master..refs/remotes/fork/master 2>&1 | Sort-Object -Unique
Write-Host ("--- затронутые файлы (сводка): ")
git -C $d diff --name-only refs/remotes/origin/master...refs/remotes/fork/master 2>&1

Write-Host "`n=== 5. Пересечение с upstream: какие файлы меняли обе стороны ==="
$a = git -C $d diff --name-only refs/remotes/origin/master...refs/remotes/fork/master 2>&1
$b = git -C $d diff --name-only refs/remotes/fork/master...refs/remotes/origin/master 2>&1
$both = @($a) | Where-Object { @($b) -contains $_ }
Write-Host ("совпадающих путей: {0}" -f @($both).Count)
@($both) | ForEach-Object { Write-Host ("   " + $_) }
