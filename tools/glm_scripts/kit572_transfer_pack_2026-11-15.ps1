# -*- coding: utf-8 -*-
# Упаковка передаваемого набора для чужой машины: добор webui + зонд + раздаточный лист +
# инструкция, одним zip. Смысл носителя: опубликованный ассет комплекта не содержит kit\serve,
# kit\strata_cli и автономный python, а пересобирать релиз ради переноса нельзя (правило
# пользователя: ассет и манифест не трогать). Поэтому долитка ездит файлами рядом.
#
# Коды возврата: 0 - собрано и гейты зелёные; 1 - находка (гейт формата или состава);
# 2 - проверка НЕ состоялась (нет входного архива, нет tar.exe, не удалось распаковать).
#
# Как запускать:
#   pwsh -NoProfile -File kit572_transfer_pack_2026-11-15.ps1            # собрать
#   pwsh -NoProfile -File kit572_transfer_pack_2026-11-15.ps1 -SelfTest  # саботаж-контроль гейтов
#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$SrcZip = 'E:\tmp\kit-webui-fix.zip',
    [string]$ScriptsDir = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts',
    [string]$Dst = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-14_session',
    [string]$Stage = 'E:\tmp\kit572-transfer-stage',
    [switch]$SelfTest
)

$ErrorActionPreference = 'Stop'
# Вердикты печатаются по-русски, а консоль кодится OEM-страницей машины: на английской Windows
# без этого броска получатель читает '?' вместо слова. Исключение законно: при перенаправлении
# вывода в файл SetConsoleOutputCP не имеет консоли и .NET кидает IOException.
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }

function Say([string]$m) { Write-Host $m }
$script:Fail = New-Object System.Collections.Generic.List[string]
function Fail([string]$m) { $script:Fail.Add($m); Write-Host "[FAIL] $m" }

function Get-Tar {
    # Полный путь обязателен: голый tar под Git Bash резолвится в GNU tar 1.35, который не
    # знает -a для zip и пишет POSIX-tar с кодом 0 - «архив не открывается» на чужой машине.
    $t = 'C:\Windows\System32\tar.exe'
    if (-not (Test-Path -LiteralPath $t)) { return $null }
    return $t
}

function Write-TransferZip {
    <# Раскладка результата: содержимое добора лежит корнем (kit\, ci\), поверх него сверху -
       инструкция, зонд и раздаточный лист. Одна распаковка в корень комплекта даёт и долитку,
       и инструменты рядом. #>
    param([string]$tar, [string]$src, [string]$stage, [string]$scripts, [string]$outZip)

    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    & $tar -x -f $src -C $stage
    if ($LASTEXITCODE -ne 0) { Fail "не удалось распаковать вход ($src), tar rc=$LASTEXITCODE"; return $null }

    foreach ($n in 'kit572_foreign_ceiling_probe_2026-11-14.ps1',
                   'kit572_probe_handout_2026-11-15.md') {
        $p = Join-Path $scripts $n
        if (-not (Test-Path -LiteralPath $p)) { Fail "нет исходника $p"; return $null }
        Copy-Item -LiteralPath $p -Destination $stage -Force
    }
    # Инструкцию кладём под именем, которое читатель видит первым в листинге архива.
    Copy-Item -LiteralPath (Join-Path $scripts 'kit572_transfer_howto_2026-11-15.md') `
              -Destination (Join-Path $stage 'HOWTO-RU.md') -Force

    if (Test-Path -LiteralPath $outZip) { Remove-Item -LiteralPath $outZip -Force }
    $parent = Split-Path $outZip -Parent
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    # Верхний уровень берётся из самой сцены, а не списком в коде: добор будущего выпуска может
    # привезти ещё один корневой каталог, и зашитый перечень тихо потерял бы его из архива.
    $top = @(Get-ChildItem -LiteralPath $stage -Force | ForEach-Object { $_.Name })
    if (-not $top.Count) { Fail "сцена $stage пуста - упаковывать нечего"; return $null }
    & $tar -a -c -f $outZip -C $stage $top
    if ($LASTEXITCODE -ne 0) { Fail "упаковщик вернул rc=$LASTEXITCODE"; return $null }
    return $outZip
}

function Test-ZipFormat([string]$zip) {
    <# Код выхода упаковщика НЕ доказывает формат: bsdtar пишет валидный контейнер и при
       подмене архиватора. Проверются обе сигнатуры - заголовок PK\3\4 и EOCD 504b0506. #>
    $b = [System.IO.File]::ReadAllBytes($zip)
    if ($b.Length -lt 22) { Fail "файл меньше минимального EOCD: $($b.Length) байт"; return $false }
    $head = [System.Text.Encoding]::ASCII.GetString($b[0..1])
    if ($head -ne 'PK') { Fail "нет заголовка PK (получено $head): $zip"; return $false }
    $eocd = ($b[($b.Length - 22)..($b.Length - 19)] | ForEach-Object { $_.ToString('x2') }) -join ''
    if ($eocd -ne '504b0506') { Fail "нет EOCD 504b0506 (получено $eocd): $zip"; return $false }
    return $true
}

function Get-Listing([string]$tar, [string]$zip) {
    # bsdtar пишет CRLF и обратные слеши даже под bash-оболочкой: нормализовать до сравнения,
    # иначе «kit/serve/server.py» не находится в листинге, где он «kit\serve\server.py\r».
    $raw = & $tar -t -f $zip
    if ($LASTEXITCODE -ne 0) { Fail "не удалось прочитать листинг $zip, rc=$LASTEXITCODE"; return $null }
    return @($raw | ForEach-Object { "$_".Trim().Replace('\', '/') } | Where-Object { $_ } |
             ForEach-Object { $_.TrimEnd('/') })
}

function Test-TransferContent([string]$tar, [string]$zip) {
    $list = Get-Listing $tar $zip
    if ($null -eq $list) { return $false }
    $ok = $true
    # Меньше 1000 записей = долитка не доехала целиком (webui-набор с runtime весит ~1123).
    if ($list.Count -lt 1000) { Fail "в архиве всего $($list.Count) записей - долитка не полная"; $ok = $false }
    # Каждый путь проверен точным совпадением элемента листинга: поиск подстрокой ловил бы
    # server.py внутри чужого каталога и молча принимал бы неполное дерево.
    foreach ($req in 'kit/runtime/python/python.exe', 'kit/serve/server.py', 'kit/strata_cli/cli.py',
                     'kit/recommend.py', 'kit/start.ps1', 'kit/tools/gguf_reader.py',
                     'HOWTO-RU.md', 'kit572_foreign_ceiling_probe_2026-11-14.ps1',
                     'kit572_probe_handout_2026-11-15.md') {
        if ($list -notcontains $req) { Fail "в архиве нет $req"; $ok = $false }
    }
    return $ok
}

function Get-Size([string]$p) { (Get-Item -LiteralPath $p).Length }
function Get-Sha([string]$p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() }

function Test-CopiesIdentical {
    <# Правка листка ПОСЛЕ упаковки оставляет в архиве прошлую редакцию - и никакой гейт состава
       этого не ловит, потому что файл на месте и имя верное. Мера: распаковать copies из готового
       архива и сверить sha256 каждого с исходником в glm\scripts. Расхождение = находка, а не
       предупреждение: человек получил бы инструкцию, расходящуюся с тем, что ему показали. #>
    param([string]$tar, [string]$zip, [string]$scripts)
    $ok = $true
    # Число реально сверенных файлов: без него прогон печатал бы «гейты зелёные» и при пустом
    # списке копий, то есть ровно в том случае, когда проверка не состоялась.
    $script:CopyChecked = 0
    $x = Join-Path (Split-Path $zip -Parent) ('kit572-verify-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $x | Out-Null
    try {
        foreach ($n in 'kit572_foreign_ceiling_probe_2026-11-14.ps1',
                       'kit572_probe_handout_2026-11-15.md', 'HOWTO-RU.md') {
            $src = if ($n -eq 'HOWTO-RU.md') { Join-Path $scripts 'kit572_transfer_howto_2026-11-15.md' }
                   else { Join-Path $scripts $n }
            $dst = Join-Path $x $n
            & $tar -x -f $zip -C $x $n
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $dst)) {
                Fail "из архива не извлекается $n (rc=$LASTEXITCODE)"; $ok = $false; continue
            }
            $a = Get-Sha $src
            $b = Get-Sha $dst
            $script:CopyChecked++
            if ($a -ne $b) { Fail "$n в архиве не совпадает с исходником: $a против $b"; $ok = $false }
        }
    } finally {
        Remove-Item -LiteralPath $x -Recurse -Force -ErrorAction SilentlyContinue
    }
    return $ok
}

function Mode-SelfTest {
    <# Гейты обязаны ловить битый вход, иначе «зелёный» вердикт ничего не значит. Три
       саботажа: валидный zip без ключевых путей, не-zip под расширением .zip, пустой файл. #>
    $script:Fail.Clear()
    $tar = Get-Tar
    if (-not $tar) { Say 'нет C:\Windows\System32\tar.exe - мера не состоялась'; return 2 }
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('kit572-pack-selftest-' +
            [guid]::NewGuid().ToString('N').Substring(0, 8))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    # Счётчики ОБЯЗАТЕЛЬНО в области script: у Chk своя локальная область, и локальные $n/$bad
    # функции печатали бы нули при реально прогнанных контролях - то есть «зелёно» на пустом
    # входе, ровно тот класс дефекта, который мерка обязана ловить у себя.
    $script:n = 0
    $script:bad = 0
    function Chk([string]$name, [scriptblock]$got, [string]$want) {
        $script:n++
        # Двоеточие сразу после имени в строке-подстановке PowerShell читает как префикс
        # области (как $env:Path), поэтому имя обязано быть в фигурных скобках: ${name}.
        $real = try { [string](& $got) } catch { "исключение: $($_.Exception.Message)" }
        if ($real -eq $want) { Write-Host "  ok   ${name} - получено '$real'" }
        else { $script:bad++; Write-Host "  ПЛОХО ${name}: получено '$real', нужно '$want'" }
    }
    try {
        # 1) валидный контейнер, неполное дерево: формат-гейт зелёный, состав должен ругаться.
        $partial = Join-Path $tmp 'partial.zip'
        Set-Content -LiteralPath (Join-Path $tmp 'a.txt') -Value 'x' -Encoding UTF8
        & $tar -a -c -f $partial -C $tmp 'a.txt'
        Chk 'формат: частичный zip всё ещё валидный контейнер' { Test-ZipFormat $partial } 'True'
        $script:Fail.Clear()
        Chk 'состав: частичный zip пойман' { Test-TransferContent $tar $partial } 'False'
        Chk 'состав: у пойманного названа причина' { $script:Fail.Count -ge 2 } 'True'
        # 2) POSIX-tar под расширением .zip - ровно тот дефект, который ловится по EOCD, а не
        #    по коду упаковщика. Пробуем снять его тем же архиватором; если bsdtar по имени
        #    файла всё равно написал zip, фикстуру делаем руками: 64 нулевых байта тоже не
        #    проходят гейт по той же причине - нет подписи.
        $fake = Join-Path $tmp 'fake.zip'
        & $tar --format=ustar -cf $fake -C $tmp 'a.txt' 2>$null
        if (Test-Path -LiteralPath $fake) {
            $probe = [System.IO.File]::ReadAllBytes($fake)
            if ($probe.Length -ge 2 -and $probe[0] -eq 0x50 -and $probe[1] -eq 0x4B) {
                [System.IO.File]::WriteAllBytes($fake, (New-Object byte[] 64))
            }
        } else {
            [System.IO.File]::WriteAllBytes($fake, (New-Object byte[] 64))
        }
        $script:Fail.Clear()
        Chk 'формат: не-zip под расширением .zip пойман' { Test-ZipFormat $fake } 'False'
        Chk 'формат: причине найденного хватает слов' { @($script:Fail | Where-Object { $_ }).Count } '1'
        # 3) пустой файл: не «находок нет», а падение по длине.
        $empty = Join-Path $tmp 'empty.zip'
        [System.IO.File]::WriteAllBytes($empty, [byte[]]@())
        $script:Fail.Clear()
        Chk 'формат: пустой файл пойман' { Test-ZipFormat $empty } 'False'
        # 4) нормализация листинга: слеши и CRLF не должны прятать реальные пути.
        $list = @(Get-Listing $tar $partial)
        Chk 'листинг: нормализован к прямым слэшам' { $list -contains 'a.txt' } 'True'
        Chk 'листинг: не содержит обратных слэшей' { ($list | Where-Object { $_ -match '\\' }).Count } '0'
        # 5) сверка копии с исходником: архив обязан краснеть, если внутри лежит прошлая
        #    редакция того же файла. Без этого гейта правка листка после упаковки уезжала бы
        #    к человеку старым текстом, а гейты состава молчали бы - имя-то на месте.
        $srcDir = Join-Path $tmp 'src'                 # подставные «glm\scripts»
        $payDir = Join-Path $tmp 'payload'             # подставная сцена упаковки
        New-Item -ItemType Directory -Force -Path $srcDir, $payDir | Out-Null
        foreach ($f in 'kit572_foreign_ceiling_probe_2026-11-14.ps1', 'kit572_probe_handout_2026-11-15.md') {
            Set-Content -LiteralPath (Join-Path $srcDir $f) -Value 'текст один' -Encoding UTF8
            Copy-Item -LiteralPath (Join-Path $srcDir $f) -Destination $payDir
        }
        Set-Content -LiteralPath (Join-Path $srcDir 'kit572_transfer_howto_2026-11-15.md') `
                    -Value 'инструкция актуальная' -Encoding UTF8
        # В архив кладем тот же HOWTO, но прошлой редакции - ровно тот дефект, что ловим.
        Set-Content -LiteralPath (Join-Path $payDir 'HOWTO-RU.md') -Value 'инструкция старая' -Encoding UTF8
        $staleZip = Join-Path $tmp 'stale.zip'
        & $tar -a -c -f $staleZip -C $payDir 'HOWTO-RU.md' 'kit572_probe_handout_2026-11-15.md' `
            'kit572_foreign_ceiling_probe_2026-11-14.ps1'
        $script:Fail.Clear()
        Chk 'сверка копии: прошлая редакция поймана' { Test-CopiesIdentical $tar $staleZip $srcDir } 'False'
        Chk 'сверка копии: названа именно несовпадающая инструкция' { (@($script:Fail) -join ' | ') -match 'HOWTO-RU' } 'True'
        Chk 'сверка копии: совпадающие файлы не названы' { (@($script:Fail) -join ' | ') -notmatch 'handout' } 'True'
        $script:Fail.Clear()
        Chk 'сверка копии: отсутствующий в архиве назван отдельно' { Test-CopiesIdentical $tar $partial $srcDir } 'False'
        Chk 'сверка копии: у отсутствующего своя формулировка' { (@($script:Fail) -join ' | ') -match 'не извлекается' } 'True'
        Say ("selftest pack: проверок=$script:n провалено=$script:bad")
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
    # Ноль прогнанных проверок - это НЕ «чисто», а «мера не состоялась»: пустой зелёный
    # прогон ровно тот дефект, который эта мерка ловит у чужих скриптов.
    if (-not $script:n) { Say 'ни одного контроля не прогнано - проверка не состоялась'; return 2 }
    if ($script:bad) { return 1 }
    return 0
}

if ($SelfTest) { exit (Mode-SelfTest) }

$tar = Get-Tar
if (-not $tar) { Say 'нет C:\Windows\System32\tar.exe - мера не состоялась'; exit 2 }
if (-not (Test-Path -LiteralPath $SrcZip)) { Say "нет входного добора $SrcZip - мера не состоялась"; exit 2 }
Say ("вход: $SrcZip $((Get-Size $SrcZip)) байт, sha256=$((Get-Sha $SrcZip).Substring(0,16))...")

$outZip = Join-Path $Dst ('kit572-transfer-' + (Get-Date).ToString('yyyy-MM-dd') + '.zip')
$made = Write-TransferZip $tar $SrcZip $Stage $ScriptsDir $outZip
if (-not $made) { Say 'сборка не состоялась'; exit 2 }

$script:Fail.Clear()
$fmt = Test-ZipFormat $made
$content = Test-TransferContent $tar $made
# Три аргумента, не четыре: у функции параметр $scripts стоит третьим, и подсунутая сюда сцена
# уводила поиск исходника в E:\tmp\...-stage - мера падала на имени, а не на содержимом.
$same = Test-CopiesIdentical $tar $made $ScriptsDir
Say ("сверка копий: $script:CopyChecked файла из архива прочитаны и сравнены с исходником")
if ($script:CopyChecked -lt 3) {
    Say "мера сверки прогнана не полностью ($script:CopyChecked из 3) - проверка не состоялась"
    exit 2
}
$bytes = Get-Size $made
$sha = Get-Sha $made
Say ("выход: $outZip")
Say ("размер: $bytes байт, записей: {0}" -f (@(Get-Listing $tar $made).Count))
Say ("sha256: $sha")
# Хэш архива не может лежать внутри него же: сайдкар рядом с файлом - единственный честный
# носитель числа, по которому получатель проверяет, что перенёс не половину.
$side = "$outZip.sha256.txt"
Set-Content -LiteralPath $side -Value @(
    ("{0}  {1}" -f $sha, (Split-Path $outZip -Leaf)),
    ("байт: {0}" -f $bytes),
    ("состав: {0} записей (добор 1123 файла + зонд, листок и HOWTO-RU.md)" -f (@(Get-Listing $tar $made).Count)),
    ("входной добор: {0} {1} байт sha256={2}" -f $SrcZip, (Get-Size $SrcZip), (Get-Sha $SrcZip)),
    (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
) -Encoding UTF8
Say ("сайдкар: $side")
if ($fmt -and $content -and $same -and -not $script:Fail.Count) { Say 'вердикт: набор собран, гейты зелёные'; exit 0 }
Say ("вердикт: находок $($script:Fail.Count)")
exit 1
