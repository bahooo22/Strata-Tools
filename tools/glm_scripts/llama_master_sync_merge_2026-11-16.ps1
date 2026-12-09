# Синк master форка llama с апстримом (16.11, 21:44).
# Шаг 1 из трёх: backup-ref -> merge --no-commit -> решение 8 modify/delete в пользу удаления
# форка -> проверка дерева против probe-эталона -> numstat для тела коммита.
# КОММИТ и ПУШ здесь НЕ делаются: их запускаю отдельными прогонами после сверки тела.
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$d = 'C:\Projects\Strata-3060Ti\llama-master'
$U = 'refs/remotes/origin/master'
$probeTree = '190a228018fffc53ab912dbaea3372a54600a371'   # из merge-tree пробы, до git rm
$paths = @(
    '.github/workflows/docker.yml',
    '.github/workflows/pr-video-demo-label.yml',
    '.github/workflows/release.yml',
    '.github/workflows/ui-build-self-hosted.yml',
    '.github/workflows/ui-build.yml',
    '.github/workflows/ui-publish.yml',
    '.github/workflows/ui-self-hosted.yml',
    '.github/workflows/ui.yml')

function Step([string]$t) { Write-Host ""; Write-Host "=== $t ===" }

Step "0. Исходные головки"
Write-Host ("master       : " + (git -C $d rev-parse --short master))
Write-Host ("origin/master: " + (git -C $d rev-parse --short $U))

Step "1. Страховка: backup/llama-master-pre-sync-2026-11-16"
git -C $d update-ref refs/heads/backup/llama-master-pre-sync-2026-11-16 42d80425ae5ec2675acea1e35d547df10d761c96
Write-Host ("rc(update-ref)=" + $LASTEXITCODE)
Write-Host ("backup ref  : " + (git -C $d rev-parse --short refs/heads/backup/llama-master-pre-sync-2026-11-16))

Step "2. merge --no-commit (ожидаем rc=1: 8 modify/delete конфликтов)"
git -C $d merge --no-commit --no-ff $U 2>&1 | ForEach-Object { Write-Host ("   " + $_) }
Write-Host ("rc(merge)=" + $LASTEXITCODE)
Write-Host "---_unmerged (porcelain):"
git -C $d status --porcelain | Select-String -Pattern '^(DU|UD|AA|AU|UA|DD)' | ForEach-Object { Write-Host ("   " + $_.Line) }

Step "3. Решаю конфликты в пользу форка (git rm)"
foreach ($p in $paths) {
    git -C $d rm --quiet -- $p 2>&1 | ForEach-Object { Write-Host ("   " + $_) }
    Write-Host ("   rm rc=" + $LASTEXITCODE + "  " + $p)
}
Write-Host "--- осталось неразрешённых:"
$left = @(git -C $d diff --name-only --diff-filter=U)
Write-Host ("   {0}" -f $left.Count)
$left | ForEach-Object { Write-Host ("   " + $_) }

Step "4. Дерево мержа против probe-эталона (после 8 удалений эталон не обязан совпадать)"
Write-Host ("tree: " + (git -C $d write-tree))
Write-Host ("probe-эталон ДО git rm: " + $probeTree)
Write-Host ("файлов в дереве: " + (@(git -C $d ls-tree -r --name-only HEAD).Count))
Write-Host ("workflow-файлов после удаления: " + (@(git -C $d ls-files '.github/workflows/*').Count))
Write-Host ("kit-build-cuda на месте: " + (git -C $d ls-files --error-unmatch '.github/workflows/kit-build-cuda.yml' 2>&1))

Step "5. numstat мержа против fork/master (для тела коммита)"
git -C $d diff --cached --numstat HEAD 2>&1
Write-Host "--- итог по строкам:"
$ns = @(git -C $d diff --cached --numstat HEAD)
Write-Host ("строк numstat: " + $ns.Count)
