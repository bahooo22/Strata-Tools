#Requires -Version 7.0
<#
.SYNOPSIS
    Переносной «быстрый фикс» для П.1 задачи #361: набор файлов, от которого веб-морда оживает на
    уже собранном комплекте - без пересборки движков.

.DESCRIPTION
    Зачем отдельный носитель, а не «докачай релиз целиком»: ассет 2026-11-13 (852 018 219 Б) уже
    лежит у пользователя и на тестируемой машине, а веб-набора в нём нет - его не существовало на
    момент той упаковки. Пересобирать 852 МиБ ради ~11 МиБ морды - значит гонять CUDA-ноги заново.
    Поэтому собираются ровно те группы, которых в старом архиве нет или которые правлены:

      kit\serve, kit\strata_control, kit\strata_cli, kit\tools - py-замыкание serve.server и
                                              статика serve\web (whitelist webfiles.py)
      kit\runtime                               - автономный интерпретатор комплекта
      kit\vendor                                - колёса jinja2 / markupsafe / regex по ABI
      kit\start.ps1, kit\recommend.py           - изменённая точка входа (исполнители B, A)
      ci\pack_kit.ps1, ci\web_closure.py, ci\smoke_kit.ps1 - изменённые носители гейтов
                                              и живая проверка обеих ног на машине

    ДВЕ БАЗЫ ВХОДА, и это не прихоть. Морда берётся из СОБРАННОГО дерева stage приёмки: набор обязан
    совпадать с тем, что реально уехало в архив, включая обрезку stdlib и дописанный ._pth. Носители
    гейтов в комплект не укладываются вовсе - мерка по списку записей архива 2026-11-14 даёт ноль
    путей kit\ci, а -RepoSrc упаковщика служит только для whitelist'ов морды. Живой источник трёх
    носителей - дерево репозитория, поэтому у него своя база и своя раскладка 'ci\' рядом с
    комплектом: на тестируемой машине должно быть чем перепроверить состав и поднять обе ноги.

    Одна упаковка = одна база: bsdtar отказывается дописывать zip, созданный ключом -a (rc=1,
    «Unrecognized archive format»), а второй относительный -C в том же вызове разрешается от уже
    сменённого каталога («could not chdir», rc=1) - проверено на этом дереве 14.11. Поэтому группы
    сходятся в зеркало-каталог жёсткими ссылками (фолбэк - копирование), и архив пишется ОДНИМ
    вызовом от одного корня. Раскладка набора = раскладка архива: корнем zip является сам комплект
    ('kit\...', 'bin\...', 'START.bat'), обёртки 'gpu-infer-kit' в списке записей нет.

    Гейты: отсутствующая или пустая группа = отказ по имени группы; зеркало обязано принять ровно
    столько файлов, сколько собрано (сорванная ссылка и неудачное копирование - отказ, а не пропуск);
    путь в наборе не имеет права встречаться дважды; архив обязан начаться с PK и нести EOCD
    504b0506 за 22 байта до конца (формат по байтам, а не по расширению) и содержать ровно столько
    записей, сколько файлов на входе (сверка списком bsdtar, а не «на глаз»). Числа групп печатаются
    всегда - по ним пишется README-пара.

    Коды возврата: 0 - набор собран и сверен; 1 - группа пуста, зеркало неполное либо состав
    разошёлся; 2 - входа нет (нет -Stage, нет -Repo, нет bsdtar), прогон не состоялся.

.EXAMPLE
    pwsh -NoProfile -File glm\scripts\kit460_portable_webui_pack_2026-11-14.ps1 `
         -Stage C:\tmp\kit464\stage\gpu-infer-kit `
         -Repo  C:\Projects\Strata-3060Ti\engine -Out E:\tmp\kit-webui-fix.zip
#>
param(
    [string]$Stage = '',
    [string]$Repo = '',
    [string]$Out = 'E:\tmp\kit-webui-fix.zip',
    [string]$Mirror = '',
    [string]$Tar = 'C:\Windows\System32\tar.exe'
)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# base = 'stage' (собранное дерево) | 'repo' (дерево репозитория); src - путь внутри базы,
# dest - путь в наборе. Порядок = порядок наложения на старый архив.
$Groups = @(
    [pscustomobject]@{ base = 'stage'; src = 'kit\serve';          dest = 'kit\serve'
                       why = 'py-замыкание serve.server и статика serve\web' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\strata_control'; dest = 'kit\strata_control'
                       why = 'управленческие модули, импортируемые сервером' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\strata_cli';     dest = 'kit\strata_cli'
                       why = 'клиентская цепочка, доходящая из serve.server' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\tools';          dest = 'kit\tools'
                       why = 'strata_tokenizer.py: экстракция по vocab.json' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\runtime';        dest = 'kit\runtime'
                       why = 'автономный интерпретатор комплекта' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\vendor';         dest = 'kit\vendor'
                       why = 'колёса jinja2 / markupsafe / regex по ABI' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\start.ps1';      dest = 'kit\start.ps1'
                       why = 'точка входа пользователя (нога Страты)' },
    [pscustomobject]@{ base = 'stage'; src = 'kit\recommend.py';   dest = 'kit\recommend.py'
                       why = 'подбор параметров под железо' },
    [pscustomobject]@{ base = 'repo'; src = 'packaging\kit\ci\pack_kit.ps1';   dest = 'ci\pack_kit.ps1'
                       why = 'носитель гейтов состава и манифеста' },
    [pscustomobject]@{ base = 'repo'; src = 'packaging\kit\ci\web_closure.py'; dest = 'ci\web_closure.py'
                       why = 'AST-замыкание, на котором держится гейт' },
    [pscustomobject]@{ base = 'repo'; src = 'packaging\kit\ci\smoke_kit.ps1';  dest = 'ci\smoke_kit.ps1'
                       why = 'живая проверка обеих ног на машине' }
)

function Fail([string]$msg, [int]$rc) {
    Write-Host "ОТКАЗ: $msg"
    exit $rc
}

if (-not $Stage) { Fail 'каталог -Stage не передан - морду брать не из чего' 2 }
if (-not (Test-Path -LiteralPath $Stage -PathType Container)) {
    Fail (("нет собранного дерева '{0}': набор не собирался, а пустой zip выглядел бы как " +
           '«проверено» там, где проверка не состоялась') -f $Stage) 2
}
if (-not $Repo) { Fail 'путь -Repo не передан - три носителя гейтов брать не из чего' 2 }
if (-not (Test-Path -LiteralPath $Repo -PathType Container)) {
    Fail (("нет дерева репозитория '{0}': без носителей гейтов на тестируемой машине нечем " +
           'перепроверить состав и поднять обе ноги') -f $Repo) 2
}
if (-not (Test-Path -LiteralPath $Tar -PathType Leaf)) {
    Fail (("нет bsdtar '{0}': сверить состав архива нечем - под Git Bash голый tar это GNU tar, " +
           'он zip не пишет') -f $Tar) 2
}
$roots = @{ stage = $Stage; repo = $Repo }

# 1. Инвентарь входа: ровно те файлы, что обязаны сесть в набор, и путь каждого в наборе.
$rows = @()
$pairs = @()
foreach ($g in $Groups) {
    $full = Join-Path $roots[$g.base] $g.src
    if (-not (Test-Path -LiteralPath $full)) {
        Fail (("группа '{0}' отсутствует в базе {1} ({2}) - {3}: доливать нечего, а молчаливая " +
               'пропускаемая группа выдала бы пользователю заведомо битый комплект') -f
              $g.dest, $g.base, $full, $g.why) 1
    }
    $item = Get-Item -LiteralPath $full
    $f = if ($item.PSIsContainer) {
        @(Get-ChildItem -LiteralPath $full -File -Recurse -Force |
          Where-Object { $_.FullName -notmatch '\\__pycache__(\\|$)' -and $_.Extension -ne '.pyc' })
    } else { @($item) }
    if ($f.Count -eq 0) {
        Fail (("группа '{0}' пуста - {1}: доливать нечего") -f $g.dest, $g.why) 1
    }
    $bytes = [int64]0
    foreach ($x in $f) { $bytes += $x.Length }
    foreach ($x in $f) {
        # Файл-группа едет в dest целиком; файл группы-каталога - в тот же относительный путь внутри
        # dest, иначе набор лег бы плоским слоем и не наложился на распакованный архив.
        $rel = if ($item.PSIsContainer) {
            Join-Path $g.dest $x.FullName.Substring($full.Length).TrimStart('\', '/')
        } else { $g.dest }
        $pairs += [pscustomobject]@{ Src = $x.FullName; Dest = $rel; Bytes = $x.Length }
    }
    $rows += [pscustomobject]@{ Path = $g.dest; Base = $g.base; Files = $f.Count
                                Bytes = $bytes; Why = $g.why }
}
$totFiles = [int64]0; $totBytes = [int64]0
foreach ($r in $rows) { $totFiles += $r.Files; $totBytes += $r.Bytes }
$dests = @($pairs | ForEach-Object { $_.Dest })
$destUnique = @($dests | Sort-Object -Unique)
if ($destUnique.Count -ne $pairs.Count) {
    Fail (("файл попал в набор дважды ({0} записей против {1} уникальных путей) - bsdtar бы это " +
           'проглотил, а приёмка нет') -f $pairs.Count, $destUnique.Count) 1
}

Write-Host ''
Write-Host ('группа'.PadRight(24) + 'база'.PadRight(8) + 'файлов'.PadRight(9) +
            'байт'.PadRight(14) + 'зачем')
foreach ($r in $rows) {
    Write-Host ((('{0}' -f $r.Path).PadRight(24)) + (('{0}' -f $r.Base).PadRight(8)) +
                (('{0}' -f $r.Files).PadRight(9)) + (('{0:N0}' -f $r.Bytes).PadRight(14)) + $r.Why)
}
Write-Host ('ИТОГО'.PadRight(24) + (''.PadRight(8)) + (('{0}' -f $totFiles).PadRight(9)) +
            (('{0:N0}' -f $totBytes).PadRight(14)) + 'вход набора')

# 2. Зеркало: одна база для одного вызова архиватора. Жёсткие ссылки - чтобы не удваивать на диске
#    интерпретатор и колёса; копирование только там, где ссылка невозможна (иные тома).
$mirrorAuto = $false
if (-not $Mirror) {
    $Mirror = Join-Path ([IO.Path]::GetTempPath()) ('kit460-mirror-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    $mirrorAuto = $true
}
if (Test-Path -LiteralPath $Mirror) { Remove-Item -LiteralPath $Mirror -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Mirror | Out-Null
$linked = 0; $copied = 0; $lost = @()
foreach ($p in $pairs) {
    $dst = Join-Path $Mirror $p.Dest
    $dir = Split-Path -Parent $dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    try {
        New-Item -ItemType HardLink -Path $dst -Target $p.Src -ErrorAction Stop | Out-Null
        $linked++
    } catch {
        try { Copy-Item -LiteralPath $p.Src -Destination $dst -Force -ErrorAction Stop; $copied++ }
        catch { $lost += ('{0} :: {1}' -f $p.Dest, $_.Exception.Message) }
    }
}
if ($lost.Count) {
    foreach ($l in @($lost | Select-Object -First 10)) { Write-Host "      | зеркало: $l" }
    Fail (("зеркало приняло {0} файлов из {1} ({2} потеряно) - упаковка по неполному зеркалу выдала " +
           'бы набор с молча пропущенными файлами') -f ($linked + $copied), $pairs.Count, $lost.Count) 1
}
$inMirror = @(Get-ChildItem -LiteralPath $Mirror -File -Recurse -Force)
if ($inMirror.Count -ne $pairs.Count) {
    Fail (("в зеркале {0} файлов против {1} на входе - раскладка разошлась до упаковки") -f
          $inMirror.Count, $pairs.Count) 1
}
Write-Host ('  зеркало: ссылок {0} + копий {1} = файлов {2} в {3}' -f
            $linked, $copied, $inMirror.Count, $Mirror)

# 3. Упаковка одним вызовом от одного корня. Список имён файл-за-файлом, а не шаблон каталога:
#    состав архива доказан этим списком, а не «паттерн что-то подобрал».
$od = Split-Path -Parent $Out
if ($od -and -not (Test-Path -LiteralPath $od)) { New-Item -ItemType Directory -Force -Path $od | Out-Null }
$listFile = Join-Path $od ((Split-Path -Leaf $Out) + '.list.txt')
[System.IO.File]::WriteAllLines($listFile, $dests, (New-Object System.Text.UTF8Encoding($false)))
if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Force }
& $Tar -a -c -f $Out -C $Mirror -T $listFile 2>&1 | ForEach-Object { Write-Host "      $_" }
$rc = $LASTEXITCODE
if ($mirrorAuto) { Remove-Item -LiteralPath $Mirror -Recurse -Force -ErrorAction SilentlyContinue }
if ($rc -ne 0) { Fail "bsdtar вернул rc=$rc - набора нет" 1 }
if (-not (Test-Path -LiteralPath $Out -PathType Leaf)) {
    Fail 'bsdtar вернул rc=0, а файла архива нет - запись не состоялась' 1
}
$b = [System.IO.File]::ReadAllBytes($Out)
if ($b.Length -lt 26 -or $b[0] -ne 0x50 -or $b[1] -ne 0x4B) {
    Fail ("заголовок архива не PK ({0}) - получился не zip" -f (($b[0..1] -join ' '))) 1
}
$eocd = (@($b[($b.Length - 22)..($b.Length - 19)] | ForEach-Object { $_.ToString('x2') }) -join '')
if ($eocd -ne '504b0506') {
    Fail ("нет EOCD 504b0506 за 22 байта до конца (получено {0}) - архив не дочитается" -f $eocd) 1
}
$entries = @(((& $Tar -t -f $Out 2>&1 | Out-String) -split "`r?`n") |
             Where-Object { $_.Trim() -ne '' } | ForEach-Object { ($_ -replace '\\', '/').Trim() })
if ($entries.Count -ne $destUnique.Count) {
    Fail (("в архиве {0} записей против {1} файлов входа - состав разошёлся") -f
          $entries.Count, $destUnique.Count) 1
}
Write-Host ''
Write-Host ("набор: {0} | {1:N0} Б | записей {2} | sha256 {3}" -f $Out,
            (Get-Item -LiteralPath $Out).Length, $entries.Count,
            (Get-FileHash -LiteralPath $Out -Algorithm SHA256).Hash.ToLower())
exit 0
