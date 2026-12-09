<#
.SYNOPSIS
    Уборка наследия линии головы llama.cpp по приказу 18.11 21:46: «проверенное - в пуш,
    непроверенное - нахер, ветки локально удалять».
.DESCRIPTION
    Режим по умолчанию - dry-run: меряет размеры и ищет FUNCTIONAL-ссылки на каждый путь
    в исполняемых носителях (glm/scripts, engine/scripts, engine/harness, engine/packaging).
    Упоминания в документации и памяти ссылкой не считаются - они печатаются отдельно.
    Правки вносит только -Apply. Носители Страты (F:\tmp\sync1622-build-strata,
    F:\tmp\sync1636-build-strata, engine\build-kit-*) в список не входят.
#>
param([switch]$Apply)
$ErrorActionPreference = 'Continue'
$engine = 'C:\Projects\Strata-3060Ti\engine'
$glmScripts = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts'

$targets = @(
    [pscustomobject]@{Kind = 'worktree'; Path = 'C:\Projects\Strata-3060Ti\engine-v2';
        Why = 'дерево compat-порта v2 (линия головы закрыта приказом)'},
    [pscustomobject]@{Kind = 'tree'; Path = 'C:\Projects\Strata-3060Ti\engine\build-api-v2-stale-2026-11-18';
        Why = 'носитель r1/r2: 184 CXX-правила без /O2, мера сама объявила пару неинтерпретируемой'},
    [pscustomobject]@{Kind = 'tree'; Path = 'C:\Projects\Strata-3060Ti\engine\build-head-1811';
        Why = 'сборка под coder-выборку; выборка вынесена за этот спринт'},
    [pscustomobject]@{Kind = 'tree'; Path = 'C:\Projects\Strata-3060Ti\engine\build-stale-cache';
        Why = 'кэш от 11.11, CMAKE_HOME_DIRECTORY указывает на путь E:/... (перенесённый кэш)'}
)
$branches = @('port/mmq-api-v2', 'port/mmq-api-v2-r3')
# Восстановимость: что остаётся достижимым после удаления локальных веток.
$recover = @(
    'origin/port/mmq-api-v2 = c27b0ab17 (запушена)',
    'backup/engine-main-pre-rollback-2026-11-18 (тег на c27b0ab17)',
    'c6865294c = тот же patch-id 330e89cda10d579ccb4adec2a4ff16809f06d8ee, что c27b0ab17',
    '3923861c5 (гейт паритета флагов) и 1aa39f9f7 (якорь оверлея) - в main'
)

function Get-DirStat([string]$p) {
    if (-not (Test-Path -LiteralPath $p)) { return @{n = 0; b = 0; exists = $false } }
    $f = @(Get-ChildItem -LiteralPath $p -Recurse -File -Force -ErrorAction SilentlyContinue)
    $sum = 0; foreach ($x in $f) { $sum += $x.Length }
    return @{n = $f.Count; b = $sum; exists = $true}
}

Write-Host '=== 1. размеры целей ==='
$total = 0
foreach ($t in $targets) {
    $s = Get-DirStat $t.Path
    $total += $s.b
    Write-Host ("{0,-8} {1}" -f $t.Kind, $t.Path)
    Write-Host ("         файлов {0}, {1:N0} Б ({2:N2} ГиБ), {3}" -f $s.n, $s.b, ($s.b / 1GB), $t.Why)
}
Write-Host ("ИТОГО освобождается: {0:N0} Б ({1:N2} ГиБ)" -f $total, ($total / 1GB))

Write-Host ''
Write-Host '=== 2. functional-ссылки (исполняемые носители) ==='
$searchRoots = @($glmScripts, (Join-Path $engine 'scripts'), (Join-Path $engine 'harness'),
                 (Join-Path $engine 'packaging'), (Join-Path $engine 'ci'))
foreach ($root in $searchRoots) {
    if (-not (Test-Path $root)) { Write-Host ("нет каталога: {0}" -f $root); continue }
    $files = @(Get-ChildItem -Path $root -Recurse -File -Include *.ps1, *.py, *.cmake, *.json, *.yml, *.bat -ErrorAction SilentlyContinue)
    Write-Host ("--- {0} ({1} исполняемых файлов)" -f $root, $files.Count)
    foreach ($t in $targets) {
        $leaf = Split-Path $t.Path -Leaf
        $hits = @()
        foreach ($f in $files) {
            if (Select-String -LiteralPath $f.FullName -SimpleMatch -Pattern $leaf -Quiet -ErrorAction SilentlyContinue) {
                $hits += $f.Name
            }
        }
        Write-Host ("    {0,-34} ссылок: {1}" -f $leaf, ($(if ($hits.Count) { $hits -join ', ' } else { 'нет' })))
    }
}

Write-Host ''
Write-Host '=== 3. локальные ветки и их достижимость ==='
foreach ($b in $branches) {
    $sha = (git -C $engine rev-parse --short $b 2>&1)
    $up = (git -C $engine rev-parse --short ("origin/" + $b) 2>&1)
    Write-Host ("{0,-24} локально {1} / origin {2}" -f $b, $sha, $up)
}
$recover | ForEach-Object { Write-Host "  сохраняется: $_" }

if (-not $Apply) {
    Write-Host ''
    Write-Host 'РЕЖИМ DRY-RUN: ни один файл и ни одна ветка не тронуты. -Apply для исполнения.'
    exit 0
}

Write-Host ''
Write-Host '=== 4. исполнение ==='
git -C $engine worktree remove --force 'C:\Projects\Strata-3060Ti\engine-v2' 2>&1 | ForEach-Object { Write-Host "  worktree remove: $_" }
Write-Host "  rc worktree remove = $LASTEXITCODE"
git -C $engine worktree prune 2>&1 | ForEach-Object { Write-Host "  prune: $_" }
foreach ($t in $targets) {
    if (-not (Test-Path -LiteralPath $t.Path)) { Write-Host ("  пропуск (уже нет): {0}" -f $t.Path); continue }
    $long = '\\?\' + $t.Path
    Remove-Item -LiteralPath $long -Recurse -Force -ErrorAction Continue
    Write-Host ("  удалено {0} (rc={1}, осталось {2})" -f $t.Path, $LASTEXITCODE, (Test-Path -LiteralPath $t.Path))
}
foreach ($b in $branches) {
    git -C $engine branch -D $b 2>&1 | ForEach-Object { Write-Host "  branch -D : $_" }
}

Write-Host ''
Write-Host '=== 5. приёмка ==='
Write-Host 'ветки:'
git -C $engine branch --list 2>&1 | ForEach-Object { Write-Host "  $_" }
Write-Host 'worktree:'
git -C $engine worktree list 2>&1 | ForEach-Object { Write-Host "  $_" }
$after = 0
foreach ($t in $targets) { $s = Get-DirStat $t.Path; $after += $s.b; Write-Host ("  {0}: {1:N0} Б" -f $t.Path, $s.b) }
Write-Host ("Свободно на C: {0:N2} ГиБ" -f ((Get-PSDrive C).Free / 1GB))
Write-Host ("Было целей {0:N0} Б, стало {1:N0} Б" -f $total, $after)
exit 0
