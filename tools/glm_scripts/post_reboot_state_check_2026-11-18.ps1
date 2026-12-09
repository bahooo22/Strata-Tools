# -*- coding: utf-8 -*-
# Один носитель замера состояния машины ПОСЛЕ перезагрузки (продолжение #33).
#
# Проверяет три предсказания из вердикта glm/2026-11-18_session/pin-shift-verdict-2026-11-18.md:
#   1) состояние машины, снимаемое перезагрузкой  -> точка пина 160k должна вернуться к ~925 pp;
#   2) скрытый графический сосед на карте         -> счётчик GPU Engine внутри точки;
#   3) деградация связки драйвер/карта            -> кернел-бенчи q8_gemv_bench / mmq_expert_bench.
#
# Режимы:
#   -SelfTest  ничего не считает и не трогает GPU: проверяет наличие носителей и печатает план
#              (ожидает rc=0; при отсутствии любого файла - rc=2).
#   (без флага) префлайт -> кернел-бенчи -> точка пина с сэмплером GPU Engine и лентой RAM ->
#              сводка против вечерних чисел 18.11. Итог пишется в отчёт.
#
# Вечернее состояние 18.11 для сравнения (тот же exe, sha 8127781f20079a00):
#   pp 603,7 / 607,9 / 608,2 / 611,3 / 611,2 (среднее 608,5, разброс 1,25 %), tg 9,1-9,3.
#   Утреннее состояние того же дня: pp 924,5 / 928,1, tg 13,9 / 15,2.
#   Кернел-бенчи вечером 18.11: q8_gemv_bench head 1 col = 486,2 ГБ/с;
#   mmq_expert_bench R 626 iq3_s gate/up = 1,542 мс / 42,6 TOPS; R 626 q8_0 down = 0,923 мс / 35,6 TOPS.

param(
    [switch]$SelfTest,
    [string]$OutDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session",
    [string]$Tag = "post-reboot"
)

$ErrorActionPreference = "Stop"
$py = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
$glm = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
$carrier = Join-Path $glm "gpu_clocks_during_point_2026-11-18.py"
$sampler = Join-Path $glm "gpu_engine_sampler_2026-11-18.py"
$ram = Join-Path $glm "ram_commit_probe_2026-11-18.py"
$pre = Join-Path $glm "stand_load_probe_2026-11-18.py"
$buildDir = "F:\tmp\sync1622-build-strata"
$kitDir = "C:\Projects\Strata-3060Ti\engine\build-kit-portable"

$need = @($py, $carrier, $sampler, $ram, $pre,
          (Join-Path $kitDir "q8_gemv_bench.exe"), (Join-Path $kitDir "mmq_expert_bench.exe"),
          (Join-Path $buildDir "strata-q36.exe"))
$missing = @($need | Where-Object { -not (Test-Path $_) })
"проверено носителей: {0}, отсутствует: {1}" -f $need.Count, $missing.Count
foreach ($m in $missing) { "  НЕТ: $m" }
if ($SelfTest) {
    "PLAN (SelfTest, GPU не трогал):"
    "  1) $py -X utf8 $pre"
    "  2) cd $kitDir; .\q8_gemv_bench.exe; .\mmq_expert_bench.exe"
    "  3) старт: $py -X utf8 $sampler --seconds 420 --label $Tag (фон)"
    "     старт: $py -X utf8 $ram --seconds 420 --label $Tag (фон)"
    "     точка: $py -X utf8 $carrier --family kat-iq4xs --window 160k --tag $Tag --build-dir $buildDir --fa -1 --extra=--tune --extra=--tune-combos=256|8"
    "  4) сводка против вечера 18.11 (pp 608,5 среднее; цель - возврат к ~925)"
    if ($missing.Count -gt 0) { exit 2 }
    exit 0
}
if ($missing.Count -gt 0) {
    "PRECHECK FAILED: нет носителей - замер не начинается"
    exit 2
}

$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$report = Join-Path $OutDir "post-reboot-report-$Tag.txt"
$log = Join-Path $OutDir "post-reboot-$Tag.log"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add(("снято: {0}    аптайм: {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"),
    ((Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime).ToString("d\.hh\:mm\:ss")))

$lines.Add("")
$lines.Add("=== 1) префлайт стенда ===")
$pre_out = & $py -X utf8 $pre 2>&1 | Out-String
$pre_rc = $LASTEXITCODE
$lines.Add($pre_out.Trim())
$lines.Add("rc префлайта = $pre_rc")
if ($pre_rc -ne 0) {
    $lines.Add("ПРЕФЛАЙТ не пустил: замер не начинается (см. вердикт в тексте выше)")
    Set-Content -Path $report -Value $lines -Encoding UTF8
    exit 1
}

$lines.Add("")
$lines.Add("=== 2) кернел-бенчи (чистая скорость GPU, без модели) ===")
Push-Location $kitDir
foreach ($b in "q8_gemv_bench", "mmq_expert_bench") {
    $o = & ".\$b.exe" 2>&1 | Out-String
    $tail = (@($o -split "`r?`n") | Where-Object { $_ -match "\S" } | Select-Object -Last 16) -join "`n"
    $lines.Add("--- $b")
    $lines.Add($tail)
}
Pop-Location

$lines.Add("")
$lines.Add("=== 3) точка пина 160k с сэмплерами внутри ===")
$sam = Start-Process -FilePath $py -ArgumentList @("-X", "utf8", $sampler, "--seconds", "420", "--label", $Tag) `
    -RedirectStandardOutput (Join-Path $OutDir "gpu-engine-inside-$Tag.txt") `
    -RedirectStandardError (Join-Path $OutDir "gpu-engine-inside-$Tag.err.txt") -NoNewWindow -PassThru
$ram_p = Start-Process -FilePath $py -ArgumentList @("-X", "utf8", $ram, "--seconds", "420", "--label", $Tag) `
    -RedirectStandardOutput (Join-Path $OutDir "ram-commit-$Tag.txt") `
    -RedirectStandardError (Join-Path $OutDir "ram-commit-$Tag.err.txt") -NoNewWindow -PassThru

& $py -X utf8 $carrier --family kat-iq4xs --window 160k --tag $Tag --build-dir $buildDir `
    --fa -1 "--extra=--tune" "--extra=--tune-combos=256|8" *>&1 | Out-File -FilePath $log -Encoding UTF8
$point_rc = $LASTEXITCODE
Wait-Process -Id $sam.Id -Timeout 90 -ErrorAction SilentlyContinue
Wait-Process -Id $ram_p.Id -Timeout 90 -ErrorAction SilentlyContinue

$lines.Add("rc точки = $point_rc (2 = сработал tg-гейт носителя, запись в JSONL при этом всё равно есть)")
foreach ($f in "gpu-engine-inside-$Tag.txt", "ram-commit-$Tag.txt") {
    $p = Join-Path $OutDir $f
    $lines.Add("--- $f")
    if (Test-Path $p) {
        $t = (Get-Content -Path $p -Encoding UTF8) -join "`n"
        $lines.Add($(if ($t.Length -gt 2500) { $t.Substring($t.Length - 2500) } else { $t }))
    } else { $lines.Add("файл не создан") }
}

$lines.Add("")
$lines.Add("=== 4) сводка против записей дня ===")
$sum = & $py -X utf8 (Join-Path $OutDir "pin_r3_vs_morning_2026-11-18.py") 2>&1 | Out-String
$lines.Add(($sum -split "`r?`n" | Where-Object { $_ -match "дельта|tag |pp |tg |stamp" } | Select-Object -Last 40) -join "`n")
Set-Content -Path $report -Value $lines -Encoding UTF8
"ОТЧЁТ: $report"
"точка rc=$point_rc; полный лог: $log"
