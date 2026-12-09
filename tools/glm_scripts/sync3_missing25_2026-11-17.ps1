# Почему kit отстал от master на 25 коммитов и что из этого попадает в бинарники.
#
# Основание (sync3_kit_vs_master_2026-11-17.ps1, 01:24, rc=0):
#   - входы сборки: llama-kit = ветка kit-all-sync (c5645b4a6), ggml-пин = 3cf03257f, engine;
#     llama-master в сборке НЕ участвует;
#   - CMakeCache прошлого цикла: GGML_OPENCL=OFF, LLAMA_BUILD_MTMD=OFF, GGML_CUDA=ON,
#     т.е. 14 mtmd-файлов и 2 opencl-файла из дельты вообще не компилируются;
#   - merge-base(origin/master, kit-all-sync) = 6b01a4767, а база прошлого синка 4303cd94a НЕ
#     предок kit-all-sync; kit против origin/master = 50 своих / 25 позади;
#   - история kit-all-sync содержит 8 мержей «синк: kit-all-sync ... origin/master», т.е.
#     перелиновка kit на master - штатный ритуал этого вечера, а не новая идея.
# Отсюда носитель отвечает на три вопроса:
#   1) кто эти 25 и сколько из них уже replay'нуто в kit эквивалентными патчами (git cherry);
#   2) сколько из них трогают ПУТИ, которые реально компилируются (остальное - шум);
#   3) сколько файлов изменится в дереве kit при перелиновке и где конфликты.
#
# Ничего не пишет в refs/дерево: git-чтение + merge-tree --write-tree (только объекты).
# Запуск: powershell -File sync3_missing25_2026-11-17.ps1
# Коды: 0 - ответ снят; 2 - git недоступен.

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
$OutputEncoding = [System.Text.Encoding]::UTF8

$Root = 'C:\Projects\Strata-3060Ti'
$KIT = "$Root\llama-kit"
$UP = 'refs/remotes/origin/master'
$BASE = '4303cd94a'

function G([string]$Dir, [string[]]$A) {
    $out = & git -C $Dir @A 2>&1
    [pscustomobject]@{ Rc = $LASTEXITCODE; Text = (@($out) -join "`n"); Lines = @($out) }
}
function N([string[]]$L) { return @(($L | Where-Object { $_ })).Count }

Write-Host ("часы: {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Date))

Write-Host ''
Write-Host '=== A. коммиты origin/master, которых нет в kit-all-sync ==='
# A..B (две точки с кареткой) = ровно right-side. kit...A (три точки) даёт СИММЕТРИЧНУЮ разность,
# т.е. 50 своих + 25 чужих = 75 - первый прогон этой секции показал 75 именно поэтому.
$miss = @(G $KIT @('log', '--oneline', '--no-decorate', $UP, '^kit-all-sync')).Lines |
    Where-Object { $_ }
Write-Host ("  всего: {0}" -f $miss.Count)
foreach ($l in $miss) { Write-Host ("    {0}" -f $l) }

Write-Host ''
Write-Host '=== B. git cherry: сколько из них уже в kit как эквивалентные патчи ==='
# --cherry / patch-id, а не ancestor: прошлый вечер проверял полноту веток именно так,
# потому что replay-коммиты дают другие хеши, но тот же патч.
$ch = G $KIT @('rev-list', '--cherry', '--right-only', '--count', ('kit-all-sync...' + $UP))
Write-Host ("  rev-list --cherry --right-only --count: {0} (было {1} без учёта эквивалентных патчей)" -f $ch.Text, $miss.Count)
Write-Host ("  rc={0}" -f $ch.Rc)

Write-Host ''
Write-Host '=== C. какие пути трогают эти 25 и компилируются ли они у нас ==='
$Cls = [ordered]@{
    'ggml-cuda  (КОМПИЛИРУЕТСЯ, GGML_CUDA=ON)'   = '^ggml/src/ggml-cuda/'
    'ggml-opencl (НЕ компилируется, OFF)'         = '^ggml/src/ggml-opencl/'
    'ggml-core/base (КОМПИЛИРУЕТСЯ)'              = '^ggml/src/ggml-(core|base|backend|ggml|muf|sfile)\.'
    'ggml прочее (КОМПИЛИРУЕТСЯ)'                 = '^ggml/'
    'src движок llama (КОМПИЛИРУЕТСЯ)'            = '^src/'
    'common (КОМПИЛИРУЕТСЯ, llama-common.dll)'    = '^common/'
    'tools/server (КОМПИЛИРУЕТСЯ, llama-server)'  = '^tools/server/'
    'tools/mtmd (НЕ компилируется, MTMD=OFF)'     = '^tools/mtmd/|^include/mtmd'
    'tools прочее (зависит от цели)'              = '^tools/'
    'examples/tests (НЕ в бинарниках сервера)'    = '^examples/|^tests/'
    'models/templates (jinja, данные)'            = '^models/'
    'python/конвертация (НЕ компилируется)'       = '^conversion/|^gguf-py/|^convert\.py$'
    '.github/workflows (CI, не бинарники)'        = '^\.github/'
    'ui/apps (веб-UI, в бинарник не входит)'      = '^ui/'
    '.devops/containers (CI, не бинарники)'       = '^\.devops/'
    'vendor (stb/hash, вливается статически)'     = '^vendor/'
    'scripts (python-обвязка)'                    = '^scripts/'
    'cmake/корень сборки'                         = '^CMakeLists\.txt$|\.cmake$|^cmake/'
    'docs/прочее'                                 = '^docs/|\.md$'
}
$total = 0; $uncls = New-Object System.Collections.Generic.List[string]
foreach ($l in $miss) {
    $h = ($l -split '\s+')[0]
    $fs = @(G $KIT @('show', '--name-only', '--format=', $h)).Lines | Where-Object { $_ }
    $hit = [ordered]@{}
    foreach ($f in $fs) {
        $found = $null
        foreach ($c in $Cls.Keys) { if ($f -match $Cls[$c]) { $found = $c; break } }
        if ($null -eq $found) { if (-not $uncls.Contains($f)) { $uncls.Add($f) } ; continue }
        if (-not $hit.Contains($found)) { $hit[$found] = 0 }
        $hit[$found] = $hit[$found] + 1
        $total++
    }
    $s = ($l -replace ('^\S+\s+'), '')
    if ($s.Length -gt 78) { $s = $s.Substring(0, 78) }
    $parts = @(); foreach ($k in $hit.Keys) { $parts += ("{0}={1}" -f ($k -split ' ')[0], $hit[$k]) }
    Write-Host ("  {0}  {1}   [{2}]" -f $h, $s, (($parts) -join ' '))
}
Write-Host ("  файлов учтено {0}; вне классов {1} (печатаю первые 25):" -f $total, $uncls.Count)
foreach ($f in ($uncls | Select-Object -First 25)) { Write-Host ("      {0}" -f $f) }

Write-Host ''
Write-Host '=== D. чем фактически отличаются деревья kit и master по компилируемым путям ==='
foreach ($p in @('ggml/src/ggml-cuda', 'src', 'common', 'tools/server', 'include', 'tools/mtmd', '.github/workflows')) {
    $r = @(G $KIT @('diff', '--name-only', ('kit-all-sync...' + $UP), '--', $p)).Lines | Where-Object { $_ }
    Write-Host ("  {0,-22} файлов различается: {1}" -f $p, $r.Count)
}

Write-Host ''
Write-Host '=== E. проба перелиновки kit-all-sync на origin/master: дельта и конфликты ==='
$mt = G $KIT @('merge-tree', '--write-tree', 'kit-all-sync', $UP)
Write-Host ("  rc={0} (0 = без конфликтов, 1 = есть конфликты)" -f $mt.Rc)
if ($mt.Rc -le 1) {
    $tree = (@($mt.Lines | Where-Object { $_ }))[0]
    Write-Host ("  дерево результата: {0}" -f $tree)
    $dd = @(G $KIT @('diff', '--name-status', 'kit-all-sync', $tree)).Lines | Where-Object { $_ }
    Write-Host ("  файлов изменится в kit при перелиновке: {0}" -f $dd.Count)
    $byst = @{}
    foreach ($l in $dd) { $s = ($l -split '\t')[0]; if (-not $byst.ContainsKey($s)) { $byst[$s] = 0 }; $byst[$s] = $byst[$s] + 1 }
    foreach ($k in $byst.Keys) { Write-Host ("      {0} : {1}" -f $k, $byst[$k]) }
    $comp = @($dd | Where-Object { $_ -match '	(src|common|tools/server|ggml/src/ggml-cuda|ggml/src/ggml-(core|base))/' })
    Write-Host ("  из них в компилируемых путях: {0}" -f $comp.Count)
    foreach ($l in ($comp | Select-Object -First 20)) { Write-Host ("      {0}" -f $l) }
} else {
    Write-Host ("  проба не состоялась: {0}" -f (@($mt.Lines | Where-Object { $_ })[0]))
}
Write-Host ''
Write-Host '  полная сводка конфликтов прошлой пробы (имена):'
$cn = @(G $KIT @('merge-tree', '--write-tree', '--name-only', 'kit-all-sync', $UP)).Lines |
    Where-Object { $_ -match 'CONFLICT' }
Write-Host ("  конфликтов: {0}" -f $cn.Count)
foreach ($l in ($cn | Select-Object -First 12)) { Write-Host ("      {0}" -f $l) }

Write-Host ''
Write-Host '=== F. почему прошлая проба против пина ggml дала rc=128 (причина, а не догадка) ==='
$pk = G $KIT @('merge-tree', '--write-tree', '3cf03257f', $UP)
Write-Host ("  rc={0}; первая строка вывода: {1}" -f $pk.Rc, (@($pk.Lines | Where-Object { $_ })[0]))

Write-Host ''
Write-Host 'ИТОГ: головы и дерево не изменены; тронуты только объекты merge-tree'
exit 0
