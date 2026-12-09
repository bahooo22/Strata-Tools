# Пуш мерж-коммита синка в форк llama.cpp + побайтовая приёмка (16.11, 21:5x).
# Пуш слияний разрешён пользователем. Только явный refspec, голый `git push` не используется.
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$d = 'C:\Projects\Strata-3060Ti\llama-master'
$NEW = '77802f175'

function Step([string]$t) { Write-Host ""; Write-Host "=== $t ===" }

Step "1. До пуша: что на сервере и что локально"
$before = git -C $d ls-remote fork refs/heads/master
Write-Host ("ls-remote fork master BEFORE: " + ($before -join ' | '))
Write-Host ("локальный master           : " + (git -C $d rev-parse master))
Write-Host ("backup-тегов на сервере    : " + (@(git -C $d ls-remote --tags fork 'refs/tags/backup/*').Count))

Step "2. Пуш fork master:master"
git -C $d push fork master:master 2>&1 | ForEach-Object { Write-Host ("   " + $_) }
Write-Host ("rc(push)=" + $LASTEXITCODE)

Step "3. После пуша: побайтовая приёмка"
$after = git -C $d ls-remote fork refs/heads/master
$remoteSha = (($after -split "`t")[0] -join '').Trim()
Write-Host ("ls-remote fork master AFTER : " + ($after -join ' | '))
$localSha = git -C $d rev-parse master
Write-Host ("локальный master            : " + $localSha)
Write-Host ("СОВПАДАЮТ Байт-в-байт      : " + ($remoteSha -eq $localSha))
Write-Host ("ожидался $NEW               : " + ($localSha.StartsWith($NEW)))

Step "4. Предок проверен: старый кончик обязан быть родителем нового"
git -C $d merge-base --is-ancestor 42d80425ae5ec2675acea1e35d547df10d761c96 $localSha
Write-Host ("rc(is-ancestor 42d80425a)=" + $LASTEXITCODE)
git -C $d merge-base --is-ancestor 4303cd94aed992aef378497b033188f251086591 $localSha
Write-Host ("rc(is-ancestor 4303cd94a)=" + $LASTEXITCODE)

Step "5. Сервер не получил лишнего: backup-теги и число refs"
Write-Host ("backup-тегов на сервере ПОСЛЕ: " + (@(git -C $d ls-remote --tags fork 'refs/tags/backup/*').Count))
Write-Host ("расхождение с апстримом СЕЙЧАС (git ls-remote через локальные ref-ы):")
Write-Host ("   ahead  fork/master..origin/master: " + (git -C $d rev-list --count refs/remotes/origin/master..refs/remotes/fork/master))
Write-Host ("   behind origin/master..fork/master: " + (git -C $d rev-list --count refs/remotes/fork/master..refs/remotes/origin/master))
