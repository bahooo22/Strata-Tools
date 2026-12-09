#Requires -Version 7.0
<#
    Приёмка РАСКЛАДКИ чужой машины без всяких прогонов движка: архив-перенос распаковывается
    во временный каталог, и из него запускаются только те носители, без которых зонд на чужой
    машине дал бы rc=2 - автономный python из добора и его recommend.py.

    Почему этого не видно из гейтов упаковщика: упаковщик сверяет ИМЕНА и БЙТЫ файлов, а не
    то, что долитый CPython вообще поднимается на машине, где Python не установлен, и что
    правленый recommend.py отвечает JSON именно для 16 ГиБ. Битый wheel-рантайм или правило,
    оставшееся 8 ГиБ-стендовым, - это молчаливая пустая статистика у получателя.

    Коды: 0 - раскладка самодостаточна; 1 - находка (предсказание не покрывает потолок
    лесенки, класс машины не назван); 2 - проверка не состоялась (нет архива, не распаковался,
    python не стартовал, recommend.py не ответил JSON).
#>
param(
    [string]$Zip = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session\kit572-transfer-2026-11-15.zip',
    [string]$Fake = 'E:\tmp\fakes\5080-16g.json',
    [string]$Layout = 'E:\tmp\kit572-layout',
    # Каркас комплекта: добор НЕ самодостаточен - правленый kit\recommend.py при импорте зовёт
    # gguf_meta, а тот ездит только в опубликованном архиве комплекта (проверено: без каркаса
    # импорт падает ModuleNotFoundError). Мера обязана эмулировать РАСКЛАДКУ получателя
    # (комплект + добор поверх), а не голый добор, иначе краснела бы на том, чего у получателя нет.
    [string]$KitRef = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit',
    # recommend.py без разобранного заголовка GGUF отказывает с именованной причиной (rc=2), поэтому мере
    # нужен настоящий файл: читается только заголовок и tensor infos, движок не запускается.
    [string]$Gguf = 'D:\Strata\models\Qwen3.6-35B-A3B-UD-IQ3_S.gguf',
    # Верхняя ступень лесенки, для неё и просится предсказание: на 16 ГиБ комплект обязан дать
    # argv и для неё, иначе зонд поднимался бы к потолку вслепую.
    [int]$Top = 229376,
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }
# Кодировка ответа python: без этих переменных долитый CPython на русскоязычной Windows пишет
# stdout в cp1251 (замерено 15.11: locale=cp1251, stdout=cp1251), а выше OutputEncoding выставлен
# в UTF-8 - кириллица в basis/classification/warnings пришла бы молча испорченной. Те же две
# переменные, что ставит комплект: kit\start.ps1:505-506.
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$script:Fail = New-Object System.Collections.Generic.List[string]
$script:Note = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { Write-Host $s }
function Fail([string]$s) { $script:Fail.Add($s); Say "[FAIL] $s" }
function Note([string]$s) { $script:Note.Add($s); Say "[note] $s" }

function Get-Tar {
    $t = 'C:\Windows\System32\tar.exe'
    if (-not (Test-Path -LiteralPath $t)) { return $null }
    return $t
}

function Invoke-Py([string]$exe, [string[]]$argv) {
    <# Прямой вызов, а не Start-Process: у Start-Process свой ExitCode пуст на машине
       пользователя (проверено), и «python не запустился» выглядел бы как «rc пустой».
       stderr уходит в файл, чтобы разбор JSON не съел служебные строки движка. #>
    if (-not (Test-Path -LiteralPath $exe)) {
        return [pscustomobject]@{ rc = 2; out = ''; err = "нет исполняемого файла $exe" }
    }
    $errFile = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-layout-err-' +
                   [guid]::NewGuid().ToString('N').Substring(0, 8) + '.txt')
    try {
        $out = & $exe @argv 2> $errFile
        $text = @($out | ForEach-Object { "$_" }) -join "`n"
        $err = ''
        if (Test-Path -LiteralPath $errFile) { $err = (Get-Content -LiteralPath $errFile -Raw -ErrorAction SilentlyContinue) }
        return [pscustomobject]@{ rc = $LASTEXITCODE; out = $text; err = $err }
    } finally {
        Remove-Item -LiteralPath $errFile -Force -ErrorAction SilentlyContinue
    }
}

function Test-Layout {
    <# Одна распаковка - ровно то, что делает получатель: содержимое архива ложится в корень
       комплекта, пути kit\... совпадают. #>
    param([string]$tar, [string]$zip, [string]$dir)
    if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    & $tar -x -f $zip -C $dir
    if ($LASTEXITCODE -ne 0) { Fail "архив не распаковался (rc=$LASTEXITCODE): $zip"; return $false }
    $need = @('kit\runtime\python\python.exe', 'kit\recommend.py', 'kit\serve\server.py',
              'kit\strata_cli\cli.py', 'kit\start.ps1', 'HOWTO-RU.md',
              'kit572_foreign_ceiling_probe_2026-11-14.ps1')
    foreach ($n in $need) {
        if (-not (Test-Path -LiteralPath (Join-Path $dir $n))) { Fail "в раскладке нет $n"; }
    }
    return ($script:Fail.Count -eq 0)
}

function Add-KitSkeleton {
    <# Эмуляция порядка получателя (сначала комплект, поверх него добор) без переноса 225 МБ
       бинарников: в раскладку добавляются ТОЛЬКО те скрипты и JSON каркаса, которых в доборе
       нет. Уже лежащие файлы не трогаются - иначе мера сама затёрла бы правленый recommend.py
       стоковым и получила бы зелёный вердикт над разрушенной долиткой. #>
    param([string]$kitRef, [string]$dir)
    $src = Join-Path $kitRef 'kit'
    if (-not (Test-Path -LiteralPath $src)) { Fail "нет каркаса комплекта $src - раскладка не эмулируется"; return $null }
    $added = @()
    # Два уровня, а не один: recommend.py берёт доказательство architectures из
    # (kit_dir.parent, kit_dir) - classify.py:76, - а в опубликованном архиве elf-proof.json и
    # build-measure.json лежат В КОРНЕ комплекта, рядом с kit\ (замерено 15.11 по листингу
    # gpu-infer-kit-2026-11-12b.zip). Кладущий только kit\ каркас недоэмулирован: комплект честно
    # откатывается на константу KIT_ARCHS и печатает «доказательства сборки нет», а мера выдала бы
    # предупреждение собственного изготовления за дефект добора.
    foreach ($lvl in @(@{ from = $src; to = (Join-Path $dir 'kit') },
                       @{ from = $kitRef; to = $dir })) {
        foreach ($f in @(Get-ChildItem -LiteralPath $lvl.from -File | Where-Object { $_.Extension -in '.py', '.json' })) {
            $dst = Join-Path $lvl.to $f.Name
            if (Test-Path -LiteralPath $dst) { continue }
            Copy-Item -LiteralPath $f.FullName -Destination $dst -Force
            $added += $f.Name
        }
    }
    return $added
}

function Get-OfflineVerdict {
    param([string]$dir, [string]$fake, [string]$gguf, [int]$top)
    $py = Join-Path $dir 'kit\runtime\python\python.exe'
    $rec = Join-Path $dir 'kit\recommend.py'
    if (-not (Test-Path -LiteralPath $gguf)) { Fail "нет GGUF для разбора заголовка: $gguf"; return $null }
    # 1) самодостаточность рантайма: import комплекта без установленного в системе python
    $code = "import sys, json; sys.path.insert(0, r'$dir\kit'); import recommend; " +
            "print(json.dumps([int(x['window']) for x in recommend.rules_for('strata')]))"
    $r = Invoke-Py $py @('-c', $code)
    if ($r.rc -ne 0 -or -not $r.out.Trim()) {
        Fail "автономный python из раскладки не дал лесенку (rc=$($r.rc)): $((($r.err -split "`n" | Where-Object { $_.Trim() } | Select-Object -First 2) -join ' | '))"
        return $null
    }
    $ladder = $null
    try { $ladder = @(($r.out.Trim() -split "`n" | Select-Object -Last 1) | ConvertFrom-Json) }
    catch { Fail "лесенка не разобрана из вывода python: $($_.Exception.Message)"; return $null }
    if (-not $ladder.Count) { Fail 'лесенка пуста: правил в доборе нет'; return $null }
    Say ("лесенка Страты из добора: $($ladder -join ', ')")
    # 2) предсказание на верхней ступени: --fake-config - штатный носитель подменного железа,
    #    он не трогает detect.py и реальный GPU, поэтому мера остаётся офлайн.
    $r2 = Invoke-Py $py @($rec, '--gguf', $gguf, '--fake-config', $fake, '--json',
                          '--engine', 'strata', '--window', "$top")
    # rc=1 у recommend.py - это «есть предупреждения» (recommend.py:1054 return 1 if
    # res["warnings"]), а не отказ: JSON на stdout целиком. Требовать ноль значило бы
    # объявить «проверка не состоялась» ровно тот случай, который и нужно увидеть.
    if ($r2.rc -ge 2 -or -not $r2.out.Trim()) {
        Fail "recommend.py на ступени ${top} не ответил (rc=$($r2.rc)): $((($r2.err -split "`n" | Where-Object { $_.Trim() } | Select-Object -First 3) -join ' | '))"
        return $null
    }
    $o = $null
    try { $o = $r2.out | ConvertFrom-Json }
    catch { Fail "recommend.py вывел не JSON на ступени ${top} (rc=$($r2.rc))"; return $null }
    if (-not $o.PSObject.Properties['launch']) { Fail "в ответе нет launch (ступень ${top})"; return $null }
    # След испорченной кодировки: U+FFFD появляется ровно тогда, когда python писал cp1251, а
    # читали как UTF-8. Ошибки разбора при этом нет - JSON структурно цел, портится только
    # русский текст внутри (basis, classification.label, warnings), то есть те поля, которые
    # потом ложатся в бандл и в профиль.
    if ($r2.out -match '\uFFFD') {
        Fail "в ответе recommend.py есть U+FFFD: stdout пришёл не в UTF-8 (rc=$($r2.rc))"
        return $null
    }
    $basis = [string]$o.basis
    $cls = ''
    $label = ''
    if ($o.PSObject.Properties['classification']) {
        # Класс и подпись берутся из полей, а не из [string] всего объекта: приведение объекта к
        # строке даёт "@{class=...; label=...}" и печатает не ответ комплекта, а его отладочный вид.
        $cls = [string]$o.classification.'class'
        $label = [string]$o.classification.label
    }
    # Источник списка архитектур в JSON у recommend.py нет: res["classification"] несёт только
    # class/label/axes/limits (recommend.py:884-885), а archs_source остаётся внутри classify.
    # Поэтому мера называет источник по файлам раскладки - в том же порядке, что читает комплект:
    # сначала kit_dir.parent, потом kit_dir (classify.py:75-76). Это и есть объяснение заметки
    # «доказательства сборки нет»: она появляется ровно когда обоих файлов в раскладке нет.
    $proof = ''
    foreach ($name in @('elf-proof.json', 'build-measure.json')) {
        foreach ($d in @($dir, (Join-Path $dir 'kit'))) {
            if (Test-Path -LiteralPath (Join-Path $d $name)) { $proof = $name; break }
        }
        if ($proof) { break }
    }
    $args = @($o.launch.args)
    # $top: без фигурных скобок PowerShell читает как префикс области (как $env:Path) - ровно
    # та же ловушка, что уже чинилась в упаковщике.
    Say ("ступень ${top}: basis='$basis' класс='$cls' ($label) fits=$($o.fits) att=$($o.rule.att_mb) res=$($o.rule.reserve_mib) N=$($o.rule.super_chunk) mtp=$($o.rule.mtp)")
    if ($proof) { Say ("архитектуры комплекта: источник - $proof из раскладки (не константа)") }
    else { Note 'в раскладке нет ни elf-proof.json, ни build-measure.json: комплект берёт константу KIT_ARCHS' }
    Say ("argv ноги: $($args -join ' ')")
    # Печатные предупреждения самого recommend.py: rc=1 значит «они есть», и без них вердикт меры
    # выглядел бы зелёным там, где комплект сам себя помечает как некалиброванный.
    foreach ($w in @($o.warnings)) { if ("$w".Trim()) { Note ("recommend.py: " + ("$w".Trim())) } }
    if ($ladder -notcontains $top) { Note "ступень $top отсутствует в лесенке добора - предсказание строится по другой формуле" }
    if ($basis -match 'calc|расч|not measured|estimate') { Note "basis='$basis': это расчёт, а не замер - зонд обязан перепроверить живым прогоном" }
    return [pscustomobject]@{ ladder = $ladder; basis = $basis; class = $cls; argv = $args; top = $top }
}

function Mode-SelfTest {
    <# Гейт обязан краснеть на заведомо битом входе, иначе «зелёный вердикт раскладки» ничего
       не значит. Посаженные находки: отсутствующий архив, пустой каталог вместо распаковки,
       python которого нет. #>
    $script:Fail.Clear()
    $tar = Get-Tar
    if (-not $tar) { Say 'нет C:\Windows\System32\tar.exe - проверка не состоялась'; return 2 }
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-layout-self-' +
            [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    # Счётчики в области script: у Chk своя локальная область, и локальные $n/$bad печатали бы
    # нули при реально прогнанных контролях - «зелёно» на пустом входе, тот самый класс
    # дефекта, который эта мера обязана ловить у самой себя.
    $script:n = 0
    $script:bad = 0
    function Chk([string]$name, [scriptblock]$got, [string]$want) {
        $script:n++
        $real = try { [string](& $got) } catch { "исключение: $($_.Exception.Message)" }
        if ($real -eq $want) { Write-Host "  ok   ${name} - '$real'" }
        else { $script:bad++; Write-Host "  ПЛОХО ${name}: '$real' нужно '$want'" }
    }
    try {
        Chk 'окружение меры: python обязан отвечать UTF-8' { "$env:PYTHONUTF8|$env:PYTHONIOENCODING" } '1|utf-8'
        Chk 'раскладка: отсутствующий архив назван' { Test-Layout $tar (Join-Path $tmp 'net-tuda.zip') $tmp } 'False'
        $emptyZip = Join-Path $tmp 'pusty.zip'
        Set-Content -LiteralPath (Join-Path $tmp 'a.txt') -Value 'x' -Encoding UTF8
        & $tar -a -c -f $emptyZip -C $tmp 'a.txt'
        Chk 'раскладка: валидный zip без долитки пойман' {
            $script:Fail.Clear(); Test-Layout $tar $emptyZip (Join-Path $tmp 'r1')
        } 'False'
        Chk 'раскладка: у пойманного названы отсутствующие пути' {
            ($script:Fail -join ' ') -match 'runtime'
        } 'True'
        # Фикстура «python отсутствует»: в качестве GGUF передан существующий файл, поэтому
        # краснеет именно на рантайме, а не на модели.
        Chk 'офлайн-вердикт: отсутствующий python назван именованной причиной' {
            $script:Fail.Clear(); (Get-OfflineVerdict $tmp (Join-Path $tmp 'a.txt') (Join-Path $tmp 'a.txt') 229376) | Out-Null
            ($script:Fail -join ' ') -match 'нет исполняемого файла'
        } 'True'
        Chk 'офлайн-вердикт: отсутствующий GGUF назван именованной причиной' {
            $script:Fail.Clear(); (Get-OfflineVerdict $tmp (Join-Path $tmp 'a.txt') (Join-Path $tmp 'net.gguf') 229376) | Out-Null
            ($script:Fail -join ' ') -match 'нет GGUF'
        } 'True'
        # Каркас меряется на своей фикстуре, а не на реальном стенде: контроль обязан работать и
        # на машине, где C:\Projects\Strata-3060Ti нет.
        Chk 'каркас: отсутствующий каркас назван именованной причиной' {
            $script:Fail.Clear(); $null = Add-KitSkeleton (Join-Path $tmp 'net-karkas') $tmp
            ($script:Fail -join ' ') -match 'нет каркаса комплекта'
        } 'True'
        Chk 'каркас: лежащий в раскладке файл НЕ затёрт, отсутствующий подложен' {
            $script:Fail.Clear()
            $skel = Join-Path $tmp 'skel\kit'; New-Item -ItemType Directory -Force -Path $skel | Out-Null
            Set-Content -LiteralPath (Join-Path $skel 'recommend.py') -Value 'STOCK' -Encoding UTF8
            Set-Content -LiteralPath (Join-Path $skel 'gguf_meta.py') -Value 'SKELETON' -Encoding UTF8
            Set-Content -LiteralPath (Join-Path $tmp 'skel\elf-proof.json') -Value 'SKELETON' -Encoding UTF8
            Set-Content -LiteralPath (Join-Path $tmp 'skel\build-measure.json') -Value 'SKELETON' -Encoding UTF8
            $r2 = Join-Path $tmp 'r2\kit'; New-Item -ItemType Directory -Force -Path $r2 | Out-Null
            Set-Content -LiteralPath (Join-Path $r2 'recommend.py') -Value 'DOLITKA' -Encoding UTF8
            Set-Content -LiteralPath (Join-Path $tmp 'r2\elf-proof.json') -Value 'DOLITKA' -Encoding UTF8
            $added = @(Add-KitSkeleton (Join-Path $tmp 'skel') (Join-Path $tmp 'r2'))
            $kept = (Get-Content -LiteralPath (Join-Path $r2 'recommend.py') -Raw).Trim()
            $keptRoot = (Get-Content -LiteralPath (Join-Path $tmp 'r2\elf-proof.json') -Raw).Trim()
            $brought = Test-Path -LiteralPath (Join-Path $r2 'gguf_meta.py')
            $broughtRoot = Test-Path -LiteralPath (Join-Path $tmp 'r2\build-measure.json')
            "$kept|$keptRoot|$brought|$broughtRoot|$($added.Count)"
        } 'DOLITKA|DOLITKA|True|True|2'
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (-not $script:n) { Say 'ни одного контроля - проверка не состоялась'; return 2 }
    Say "layout selftest: проверок=$script:n провалено=$script:bad"
    if ($script:bad) { return 1 }
    return 0
}

if ($SelfTest) { exit (Mode-SelfTest) }

$tar = Get-Tar
if (-not $tar) { Say 'нет системного архиватора - проверка не состоялась'; exit 2 }
if (-not (Test-Path -LiteralPath $Zip)) { Say "нет архива-переноса $Zip - проверка не состоялась"; exit 2 }
if (-not (Test-Path -LiteralPath $Fake)) { Say "нет подмены железа $Fake - проверка не состоялась"; exit 2 }
if (-not (Test-Path -LiteralPath $Gguf)) { Say "нет GGUF $Gguf - предсказание комплекта неоткуда снять"; exit 2 }
Say ("вход: {0} {1} байт, подмена: {2}, gguf: {3}" -f (Split-Path $Zip -Leaf), (Get-Item -LiteralPath $Zip).Length, $Fake, $Gguf)

if (-not (Test-Layout $tar $Zip $Layout)) { Say 'раскладка не собрана - проверка не состоялась'; exit 2 }
Say "раскладка: $Layout (пути долитки на месте)"
$skeleton = Add-KitSkeleton $KitRef $Layout
if ($null -eq $skeleton) { Say 'каркас комплекта не подложен - проверка не состоялась'; exit 2 }
Say ("каркас комплекта: подложено $($skeleton.Count) отсутствующих файлов - $($skeleton -join ', '); бинарники мере не нужны, движок не запускается")
$v = Get-OfflineVerdict $Layout $Fake $Gguf $Top
if (-not $v) { Say 'офлайн-предсказание не снято - проверка не состоялась'; exit 2 }

$fine = $true
if (-not $v.class) { Fail 'класс машины не назван: колонка class в статистике будет пустой'; $fine = $false }
if (-not ($v.argv -join ' ')) { Fail 'предсказанный argv пуст: зонду нечего запускать на этой ступени'; $fine = $false }
Say ("вердикт: $($script:Fail.Count) находок, $($script:Note.Count) предупреждений")
if (-not $fine) { exit 1 }
exit 0
