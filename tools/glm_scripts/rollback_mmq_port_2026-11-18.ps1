# Префлайт и откат compat-порта STRATA_MMQ_API_V2 из main движка (план tall-heath-raven, куски 0 и 1А).
# Режимы:
#   probe   - только чтение: состояние engine/llama.cpp, numstat коммита порта, метка порта в cuda.cmake,
#             пин в UPSTREAM.md, ветки/теги, активные компиляторы, гейт паритета флагов на обоих деревьях.
#   backup  - тег-страховка backup/engine-main-pre-rollback-2026-11-18 на голове main (идемпотентен).
#   branch  - завести port/mmq-api-v2 на коммите порта (идемпотентен).
#   detach  - снять main на 7a546bad8 через git reset --keep: --keep отказывается трогать дерево, если
#             чужая незакоммиченная правка перекрывается - это и есть защита от потери чужой работы.
#   verify  - приёмка: HEAD = 7a546bad8, связь с origin/main, меток порта в дереве нет, ветка и тег на месте.
# Пуш ветки здесь не делается - он отдельным явным шагом.
# Возвраты: 0 зелёный; 3 предпосылка не выполнена; 4 git не вызывается или команда не отработала
#           (проверка не состоялась - это не «чисто»).
param([string]$Mode = "probe")

$ErrorActionPreference = "Continue"
$eng  = "C:\Projects\Strata-3060Ti\engine"
$ll   = "C:\Projects\Strata-3060Ti\llama.cpp"
$port = "c27b0ab17"           # коммит compat-порта, сейчас - голова main
$base = "7a546bad8"           # main без порта = origin/main
$tag  = "backup/engine-main-pre-rollback-2026-11-18"
$br   = "port/mmq-api-v2"
$pin  = "3cf03257f"
$gate = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\cxx_flags_parity_gate_2026-11-18.ps1"

# Зонд обязан различать «git не найден» и «объект не найден»: без этого шага пустой вывод
#Read-Only-проверки превращался в ложный отказ (18.11, первый прогон префлайта).
$ver = @(& git --version 2>&1 | ForEach-Object { "$_" })
if ($LASTEXITCODE -ne 0) {
    Write-Host "ОТКАЗ МЕРКИ: git не вызывается из PowerShell (rc=$LASTEXITCODE): $($ver -join ' | ')"
    exit 4
}
Write-Host ("git: {0}" -f ($ver -join ""))

# Одна строка вывода git + rc.  Пустой текст с rc=0 - тоже находка, а не успех.
function GitOne([string]$repo, [string[]]$ga) {
    $o = @(& git -C $repo @ga 2>&1 | ForEach-Object { "$_" })
    [pscustomobject]@{ rc = $LASTEXITCODE; text = ($o -join " / ") }
}
function GitMany([string]$repo, [string[]]$ga) {
    $o = @(& git -C $repo @ga 2>&1 | ForEach-Object { "$_" })
    Write-Host ("  [{0}] rc={1}" -f ($ga -join " "), $LASTEXITCODE)
    foreach ($l in $o) { Write-Host "      $l" }
    return @($o)
}

$gHead = GitOne $eng @("rev-parse", "--short", "HEAD")
Write-Host ("HEAD engine = {0} (rc={1})" -f $gHead.text, $gHead.rc)
$gPort = GitOne $eng @("cat-file", "-e", $port)
if ($gPort.rc -ne 0) { Write-Host "ОТКАЗ: коммит порта $port не найден: $($gPort.text)"; exit 3 }
Write-Host ("коммит порта $port присутствует, база без порта = $base")

if ($Mode -in @("probe", "verify")) {
    GitMany $eng @("status", "-sb", "--porcelain=v1") | Out-Null
    GitMany $eng @("log", "-3", "--format=%h %ad %s", "--date=format:%d.%m %H:%M") | Out-Null
    GitMany $eng @("rev-list", "--left-right", "--count", "main...origin/main") | Out-Null
    GitMany $eng @("show", "--numstat", "--format=%h %s", $port) | Out-Null
    GitMany $eng @("branch", "-a", "--format=%(refname:short) %(objectname:short)") | Out-Null
    GitMany $eng @("tag", "-l", "backup/*") | Out-Null
    GitMany $ll @("status", "-sb", "--porcelain=v1") | Out-Null
    GitMany $ll @("log", "-1", "--format=%h %ad %s", "--date=format:%d.%m %H:%M") | Out-Null
    GitMany $ll @("remote", "-v") | Out-Null
    GitMany $ll @("rev-list", "--left-right", "--count", "master...upstream/master") | Out-Null
}

if ($Mode -eq "probe") {
    $hits = @(Select-String -Path (Join-Path $eng "cmake\backends\cuda.cmake") -Pattern "STRATA_MMQ_API_V2" -SimpleMatch)
    Write-Host ("меток STRATA_MMQ_API_V2 в cmake/backends/cuda.cmake: {0}" -f $hits.Count)
    $pinLine = @(Select-String -Path (Join-Path $eng "third_party\strata-ggml\UPSTREAM.md") -Pattern $pin -SimpleMatch)
    Write-Host ("упоминаний пина {0} в UPSTREAM.md: {1}" -f $pin, $pinLine.Count)
    $busy = @(Get-Process cl, nvcc, ninja, cmake, link -ErrorAction SilentlyContinue)
    Write-Host ("активных компиляторов: {0}{1}" -f $busy.Count, $(if ($busy.Count) { " (" + (($busy.Name | Sort-Object -Unique) -join ", ") + ")" } else { "" }))
    # Гейт паритета флагов, контроль саботажем: на битом build-api-v2 обязан упасть, на пин-дереве пройти.
    & $gate -Tree "C:\Projects\Strata-3060Ti\engine\build-api-v2" -Ref "F:\tmp\sync1622-build-strata"
    Write-Host ("гейт флагов v2 (ожидаем 3 - дерево собрано без /O2): rc=$LASTEXITCODE")
    & $gate -Tree "F:\tmp\sync1622-build-strata"
    Write-Host ("гейт флагов пин (ожидаем 0): rc=$LASTEXITCODE")
    exit 0
}

if ($Mode -in @("backup", "branch", "detach", "verify")) {
    $onMain = (GitOne $eng @("rev-parse", "--abbrev-ref", "HEAD")).text
    if ($onMain -ne "main") { Write-Host "ОТКАЗ: engine на ветке '$onMain', а не main - чужое переключение, разбираюсь руками"; exit 3 }
}

if ($Mode -eq "backup") {
    $t = GitOne $eng @("tag", "-l", $tag)
    if ($t.text -ne "") { Write-Host "тег-страховка уже есть: $tag -> $($t.text)"; exit 0 }
    GitMany $eng @("tag", $tag, $port) | Out-Null
    $chk = GitOne $eng @("rev-parse", "--short", $tag)
    Write-Host ("тег {0} = {1} (ожидаем {2})" -f $tag, $chk.text, $port)
    exit $(if ($chk.rc -ne 0 -or $chk.text -ne $port) { 4 } else { 0 })
}

if ($Mode -eq "branch") {
    $ex = GitOne $eng @("rev-parse", "--verify", $br)
    if ($ex.rc -eq 0) { Write-Host "ветка уже есть: $br -> $($ex.text)"; exit 0 }
    GitMany $eng @("branch", $br, $port) | Out-Null
    $chk = GitOne $eng @("rev-parse", "--short", $br)
    Write-Host ("ветка {0} = {1} (ожидаем {2})" -f $br, $chk.text, $port)
    exit $(if ($chk.rc -ne 0 -or $chk.text -ne $port) { 4 } else { 0 })
}

if ($Mode -eq "detach") {
    if ((GitOne $eng @("rev-parse", "--verify", $br)).rc -ne 0) {
        Write-Host "ОТКАЗ: ветка $br не заведена - без неё detach бросает коммит порта"; exit 3
    }
    GitMany $eng @("reset", "--keep", $base) | Out-Null
    $rcKeep = $LASTEXITCODE
    if ($rcKeep -ne 0) { Write-Host "ОТКАЗ: git reset --keep не отработал (rc=$rcKeep) - дерево не тронуто"; exit 4 }
    GitMany $eng @("log", "-1", "--format=%h %s") | Out-Null
    GitMany $eng @("status", "-sb", "--porcelain=v1") | Out-Null
    exit 0
}

if ($Mode -eq "verify") {
    $rc = 0
    $h = (GitOne $eng @("rev-parse", "--short", "HEAD")).text
    Write-Host ("HEAD = $h (ожидаем $base)"); if ($h -ne $base) { $rc = 3 }
    $ab = (GitOne $eng @("rev-list", "--left-right", "--count", "main...origin/main")).text
    Write-Host ("main против origin/main: $ab")
    $hits = @(Select-String -Path (Join-Path $eng "cmake\backends\cuda.cmake") -Pattern "STRATA_MMQ_API_V2" -SimpleMatch)
    Write-Host ("меток порта в cuda.cmake = $($hits.Count) (ожидаем 0)"); if ($hits.Count -ne 0) { $rc = 3 }
    $b = (GitOne $eng @("rev-parse", "--short", $br)).text
    Write-Host ("ветка $br = $b (ожидаем $port)"); if ($b -ne $port) { $rc = 3 }
    $t = (GitOne $eng @("rev-parse", "--short", $tag)).text
    Write-Host ("тег $tag = $t (ожидаем $port)"); if ($t -ne $port) { $rc = 3 }
    $pl = @(Select-String -Path (Join-Path $eng "third_party\strata-ggml\UPSTREAM.md") -Pattern $pin -SimpleMatch)
    Write-Host ("пин $pin в UPSTREAM.md: $($pl.Count) упоминаний"); if ($pl.Count -eq 0) { $rc = 3 }
    Write-Host $(if ($rc -eq 0) { "приёмка 1А зелёная: main чист от порта, порт живёт в ветке и под тегом" } else { "приёмка 1А КРАСНАЯ" })
    exit $rc
}

Write-Host "ОТКАЗ: неизвестный режим $Mode"; exit 4
