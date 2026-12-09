# Носитель «strata на голове форка bahooo22/Strata»: штатная сборка движка CI-входом, без -GgmlDir llama.cpp.
# Приказ 18.11 12:12: «strata на своей head! не нужно пересобирать на head llama» - то есть собирается
# main форка Strata (на съёмке ниже меряется и печатается), а ggml берётся вендорный
# (third_party/strata-llama = ровно тот пин, что CI кладёт в ggml-pin по GGML_PIN).
# Вход скопирован с kit-build.yml:165-170 (StrataSrc / GgmlDir / Cuda / Out / Engines strata / Arch / SkipProbe),
# приёмка маркерами - kit-build.yml:179-182 (patch_markers.py --engine strata по обоим exe),
# плюс гейт паритета флагов компилятора (cxx_flags_parity_gate) - без него сравнение сборок бессмысленно.
# Чужие носители не трогаются: дерево build-kit-portable и bin/ остаются как были, всё уходит в
# отдельное дерево и отдельный Out.
# Режимы: probe (только чтение, префлайт) | build (сборка + обе приёмки) | verify (приёмка готового дерева).
# Возвраты: 0 зелено; 3 предпосылка не выполнена; 4 сборка или приёмка не отработала.
param([string]$Mode = "probe")

$ErrorActionPreference = "Continue"
$eng   = "C:\Projects\Strata-3060Ti\engine"
$src   = $eng
$ggml  = Join-Path $eng "third_party\strata-llama"
$cuda  = "F:\CUDA\cuda-13.3-kit"
$bd    = Join-Path $eng "build-head-1811"
$out   = "E:\tmp\head-1811-kit"
$archs = "86;89;120"
$ci    = Join-Path $eng "packaging\kit\ci"
$py    = Join-Path $eng ".venv\Scripts\python.exe"
$gate  = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\cxx_flags_parity_gate_2026-11-18.ps1"

function Head([string]$title, [int]$rc) { Write-Host ("--- {0} (rc={1})" -f $title, $rc) }

# ---- общее: что именно за голова собирается ---------------------------------------------------------
$gitExe = @("C:\Program Files\Git\mingw64\bin\git.exe", "C:\Program Files\Git\cmd\git.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $gitExe) { Write-Host "ОТКАЗ МЕРКИ: git.exe не найден по известным путям"; exit 4 }
$engHead = @(& $gitExe -C $eng log -1 --format="%h %ad %s" --date=format:"%d.%m %H:%M" 2>&1 | ForEach-Object { "$_" })
$engBranch = @(& $gitExe -C $eng rev-parse --abbrev-ref HEAD 2>&1 | ForEach-Object { "$_" })
$engAb = @(& $gitExe -C $eng rev-list --left-right --count "HEAD...origin/main" 2>&1 | ForEach-Object { "$_" })
$ggmlTop = @(& $gitExe -C $ggml rev-parse --show-toplevel 2>&1 | ForEach-Object { "$_" })
$pinTxt = if ((($ggmlTop -join "").TrimEnd('\', '/')).Replace('/', '\') -eq $eng) {
    # third_party/strata-llama - не отдельный репозиторий, а вендорный срез внутри engine:
    # git поднимается к родителю, и "головой ggml" оказалось бы HEAD движка - это враньё.
    $pinLine = @(Select-String -Path (Join-Path $eng "third_party\strata-ggml\UPSTREAM.md") -Pattern "3cf03257f" -SimpleMatch | Select-Object -First 1)
    if ($pinLine) { "срез репозитория engine, " + $pinLine.Line.Trim() } else { "срез репозитория engine, метки пина в UPSTREAM.md нет" }
} else { "отдельный верх {0}" -f ($ggmlTop -join "") }
Write-Host ("голова форка Strata: {0} ({1})" -f ($engBranch -join ""), ($engHead -join ""))
Write-Host ("HEAD против origin/main: {0}" -f ($engAb -join ""))
Write-Host ("вендорный ggml {0}: {1}" -f $ggml, $pinTxt)

if ($Mode -eq "probe") {
    $bad = @()
    $need = @(
        (Join-Path $ci "build_kit.ps1"),
        (Join-Path $ci "patch_markers.py"),
        $py,
        (Join-Path $cuda "bin\nvcc.exe"),
        (Join-Path $ggml "ggml\src\ggml-cuda\mmq.cuh")
    )
    foreach ($p in $need) {
        if (-not (Test-Path $p)) { $bad += $p }
    }
    if ($bad.Count -gt 0) { Write-Host "ОТКАЗ: нет входных файлов:"; $bad | ForEach-Object { Write-Host "  $_" }; exit 3 }
    if (Test-Path (Join-Path $bd "build.ninja")) { Write-Host "ОТКАЗ: дерево $bd уже сконфигурировано - носитель рассчитан на холодное"; exit 3 }
    $busy = @(Get-Process cl, nvcc, ninja, cmake, link -ErrorAction SilentlyContinue)
    if ($busy.Count -gt 0) { Write-Host ("ОТКАЗ: окно компиляции занято: {0}" -f (($busy.Name | Sort-Object -Unique) -join ", ")); exit 3 }
    New-Item -ItemType Directory -Force -Path $out | Out-Null
    Write-Host "префлайт зелёный: входы на месте, дерево холодное, компиляторов нет"
    Write-Host ("Out = {0}, BuildDir = {1}, Arch = {2}" -f $out, $bd, $archs)
    exit 0
}

if ($Mode -in @("build", "verify")) {
    $exe1 = Join-Path $bd "strata-q36.exe"
    $exe2 = Join-Path $bd "strata.exe"
    if ($Mode -eq "build") {
        # Тот же список аргументов, что в CI; -StrataBuildDir - локальное расширение носителя, чтобы
        # не писать в чужие деревья (CI собирает в strata\build-kit).
        $argv = @(
            "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", (Join-Path $ci "build_kit.ps1"),
            "-StrataSrc", $src, "-GgmlDir", $ggml, "-Cuda", $cuda, "-Out", $out,
            "-StrataBuildDir", $bd, "-Engines", "strata", "-Arch", $archs, "-SkipProbe"
        )
        Write-Host "=== сборка strata на голове форка (холодное дерево) ==="
        $t0 = Get-Date
        & powershell @argv
        $rc = $LASTEXITCODE
        $min = [math]::Round(((Get-Date) - $t0).TotalMinutes, 1)
        Head "build_kit rc" $rc
        Write-Host ("время сборки: {0} мин" -f $min)
        if ($rc -ne 0) {
            Write-Host "хвост лога сборки:"
            $log = Join-Path $out "build-strata.log"
            if (Test-Path $log) { Get-Content $log -Tail 40 | ForEach-Object { Write-Host "  $_" } } else { Write-Host "  лога $log нет" }
            exit 4
        }
    }
    foreach ($e in @($exe1, $exe2)) {
        if (-not (Test-Path $e)) { Write-Host "ОТКАЗ: нет $e"; exit 4 }
        Write-Host ("  {0} = {1:N0} Б, {2}" -f (Split-Path $e -Leaf), (Get-Item $e).Length, (Get-Item $e).LastWriteTime.ToString("dd.MM HH:mm:ss"))
    }
    # Приёмка 1: маркеры наших патчей в exe - вход как в kit-build.yml:179-182.
    $mk = Join-Path $out "markers-strata.json"
    & $py (Join-Path $ci "patch_markers.py") --engine strata --bin $exe1 --bin $exe2 --out $mk
    Head "patch_markers" $LASTEXITCODE
    if ($LASTEXITCODE -ne 0) { exit 4 }
    # Приёмка 2: паритет флагов нового дерева (все CXX-правила с /O2) и равенство CUDA-флагов пин-дереву.
    & $gate -Tree $bd -Ref "F:\tmp\sync1622-build-strata"
    $rcGate = $LASTEXITCODE
    Head "гейт флагов нового дерева" $rcGate
    if ($rcGate -ne 0) { Write-Host "СБОРКА НЕПРИЕМЛЕМА: флаги не совпадают - по этому носителю замеры не снимаются"; exit 4 }
    Write-Host "носитель головы принят: сборка, маркеры и паритет флагов зелёные"
    exit 0
}

Write-Host "ОТКАЗ: неизвестный режим $Mode"; exit 3
