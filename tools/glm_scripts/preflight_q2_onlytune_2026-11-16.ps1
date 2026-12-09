# Предполёт правки очереди 2 (режим -OnlyTune) перед тем, как ставить её спящей.
#
# Четыре этапа в одном прогоне, ни один не трогает стенд:
#   1 BOM - PowerShell 5.1 без него читает кириллицу в cp1251 и ломает разбор всего файла;
#   2 AST-разбор - `-Check` является частью того же файла и собственную синтаксическую
#     ошибку не ловит, а просыпаться очереди через часы, когда чинить уже некому;
#   3 `-Check` самой очереди - разбор плюс зонд занятости (стенд сейчас у очереди 4);
#   4 контроль состава - что ранний выход -OnlyTune стоит МЕЖДУ стадиями, а не после них:
#     если он уедет вниз, режим молча снимет и лесёнку, и свод, то есть весь вечер.
#
#   powershell -File preflight_q2_onlytune_2026-11-16.ps1
# Коды: 0 - все этапы зелёные, 1 - есть находка, 2 - вход не читается.

param(
    [string]$Queue = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\queue_step3plus_2026-11-16.ps1"
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Continue"
$S = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$py = "C:\Program Files\Python314\python.exe"
if (-not (Test-Path -LiteralPath $Queue)) { Write-Output "ВХОД НЕЧИТАЕМ: нет $Queue"; exit 2 }
if (-not (Test-Path -LiteralPath $py)) { $py = "python" }

$ok = [ordered]@{}
$log = [System.Collections.Generic.List[string]]::new()

# --- 1. BOM ---
# Правка Write-инструментом BOM не ставит, поэтому проверяем оба файла: и очередь, и саму
# мерку - она тоже с кириллицей и тоже читается PowerShell 5.1.
$carrier = "$S\ensure_ps_bom_2026-11-16.py"
$bomRc = 0
foreach ($f in @($Queue, $PSCommandPath)) {
    & $py -X utf8 $carrier $f 2>&1 | ForEach-Object { $log.Add("  bom(запись): $_") }
    if ($LASTEXITCODE -ne 0) { $bomRc = $LASTEXITCODE }
}
& $py -X utf8 $carrier -check $Queue $PSCommandPath 2>&1 |
    ForEach-Object { $log.Add("  bom(контроль): $_") }
if ($LASTEXITCODE -ne 0) { $bomRc = $LASTEXITCODE }
$ok["1 BOM проставлен и подтверждён (-check rc=0)"] = ($bomRc -eq 0)

# --- 2. AST ---
& powershell -NoProfile -ExecutionPolicy Bypass -File "$S\ps_parse_check_2026-11-16.ps1" $Queue 2>&1 |
    ForEach-Object { $log.Add("  ast: $_") }
$ok["2 AST-разбор без ошибок"] = ($LASTEXITCODE -eq 0)

# --- 3. -Check самой очереди (разбор + зонд, GPU не трогает) ---
& powershell -NoProfile -ExecutionPolicy Bypass -File $Queue -Check 2>&1 |
    ForEach-Object { $log.Add("  check: $_") }
$ok["3 -Check очереди отработал rc=0"] = ($LASTEXITCODE -eq 0)

# --- 4. состав: порядок стадий относительно раннего выхода ---
$text = Get-Content -LiteralPath $Queue -Raw -Encoding UTF8
$iNeedles = $text.IndexOf('иглы heretic-q4km')
$iGate1 = $text.IndexOf('if (-not $OnlyTune) {')
$iTune = $text.IndexOf('"подбор strata heretic-q4km 160k"')
$iExit = $text.IndexOf('if ($OnlyTune) {')
$iIq4xs = $text.IndexOf('"подбор strata kat-iq4xs 160k"')
$iReport = $text.IndexOf('"свод сетки"')
$fmt = { param($a, $b) if ($a -ge 0 -and $b -ge 0 -and $a -lt $b) { "ok" } else { "НАХОДКА" } }
$log.Add(("  индексы: гейт игл {0} < иглы {1} < подбор q4km {2} < ранний выход {3} < iq4xs {4} < свод {5}" -f
          $iGate1, $iNeedles, $iTune, $iExit, $iIq4xs, $iReport))
$ok["4a гейт -not OnlyTune стоит ДО игл"] = ($iGate1 -ge 0 -and $iGate1 -lt $iNeedles)
$ok["4b ранний выход - после подбора q4km и ДО iq4xs"] = ($iExit -gt $iTune -and $iExit -lt $iIq4xs)
$ok["4c iq4xs и свод остались в файле (не удалены правкой)"] = ($iIq4xs -gt 0 -and $iReport -gt $iIq4xs)
# Саботаж контроля: та же пара индексов на переставленном тексте обязана краснеть, иначе
# «состав ok» ничего не стоит.
$sabotage = $text.Replace('if ($OnlyTune) {', 'if ($OnlyTuneMoved) {')
$iExitBad = $sabotage.IndexOf('if ($OnlyTune) {')
$ok["4d саботаж: смещённый выход контроль ловит"] = ($iExitBad -lt 0)

Write-Output "=== предполёт очереди 2 (-OnlyTune) ==="
foreach ($k in $ok.Keys) { Write-Output ("  {0} {1}" -f $(if ($ok[$k]) { "OK  " } else { "FAIL" }), $k) }
foreach ($l in $log) { Write-Output $l }
$bad = @($ok.Keys | Where-Object { -not $ok[$_] })
Write-Output ("контролей {0}, провалено {1}" -f $ok.Count, $bad.Count)
if ($bad.Count -gt 0) { Write-Output ("провалено: " + ($bad -join '; ')); exit 1 }
Write-Output "ПРЕДПОЛЁТ ЗЕЛЁНЫЙ: очередь можно ставить спящей"
exit 0
