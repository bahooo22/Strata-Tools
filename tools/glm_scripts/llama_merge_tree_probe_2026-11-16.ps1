$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$d = 'C:\Projects\Strata-3060Ti\llama-master'
$F = 'refs/remotes/fork/master'   # 42d80425a — 53 коммита пользователя
$U = 'refs/remotes/origin/master' # 20 коммитов апстрима

Write-Host "=== 1. Головки и merge-base ==="
Write-Host ("fork/master  : " + (git -C $d rev-parse $F))
Write-Host ("origin/master: " + (git -C $d rev-parse $U))
Write-Host ("merge-base   : " + (git -C $d merge-base $F $U))

Write-Host "`n=== 2. Пробный мерж БЕЗ касания рабочего дерева (git merge-tree) ==="
# merge-tree пишет в stdout "<<<<<<<" на конфликт; ничего не коммитит и не трогает index.
$mt = git -C $d merge-tree --write-tree --name-only $F $U 2>&1
$mtStr = @($mt) -join "`n"
Write-Host ("rc(merge-tree)=" + $LASTEXITCODE)
Write-Host ("вывод (первые строки — изменённые файлы, после пустой строки — конфликты):")
@($mt) | Select-Object -First 40 | ForEach-Object { Write-Host ("   " + $_) }
Write-Host ("полный вывод сохранён: E:\\tmp\\llama_sync_check_2026-11-16_merge-tree.txt")
@($mt) | Set-Content -Encoding UTF8 'E:\tmp\llama_sync_check_2026-11-16_merge-tree.txt'

Write-Host "`n=== 3. Файлы с реальными конфликтами ==="
$idx = @($mt).FindIndex({ param($x) $x -eq '' })
if ($idx -lt 0) { Write-Host "   конфликтов нет (чистый мерж)" }
else { @($mt) | Select-Object -Skip ($idx + 1) | Where-Object { $_ -ne '' } | ForEach-Object { Write-Host ("   " + $_) } }

Write-Host "`n=== 4. Что дают 20 коммитов апстрима (по файлам-кандидатам) ==="
git -C $d log --oneline --format='%h %ad %s' --date=format:'%m-%d %H:%M' "$F..$U" | Select-Object -First 25

Write-Host "`n=== 5. Резервные refs, которые уже есть под рукой ==="
git -C $d for-each-ref --format='%(refname) %(objectname:short)' refs/heads/backup refs/tags/backup 2>&1 | Select-Object -First 10
Write-Host ("локальный master: " + (git -C $d rev-parse --short master) + "  (совпадает с fork/master: " + (git -C $d rev-parse --short $F) + ")")
