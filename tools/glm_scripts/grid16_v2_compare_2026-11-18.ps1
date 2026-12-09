# Тестовая сетка сравнения 160k: strata на пине 3cf03257f против strata на новой голове llama.cpp.
# Приказ 18.11: «strata на старой версии llama.cpp и собери strata на новой версии и сделай
# тестовую сетку сравнения на любой модели с ssd, на максимальном окне (160к или выше)».
# Модель: KAT-Coder IQ4_XS с D: SSD (лучшая рамка 16.11), окно 160k, точка = лучшая комбинация
# подбора 16.11 att-mb 256 / SUPER_CHUNK 8 (grid16-best-kat-iq4xs-strata.json, pp 927.0 tg 14.9;
# reserve 512 берётся таблицей FAMILIES). Носитель точки - штатный grid16_run_2026-11-16.py:
# tune-путь передаёт комбинацию в профиль без правки таблицы, поле build в записи jsonl
# несёт имя каталога exe (носитель различим: sync1622-build-strata против build-api-v2).
# Повторы: tune снимает комбинацию один раз за прогон, поэтому повторы = два запуска
# на носитель с разными тегами; порядок точек чередует носители (pin, v2, pin, v2) -
# защита от дрейфа теплового состояния между сериями.
# Гейты до старта (все обязательные, отказ rc=3):
#   1) сборка не идёт (нет nvcc/cl/ninja) - окно компиляции не пересекается;
#   2) оба exe + strata_kq.dll на месте;
#   3) модель на SSD (disk_of, приказ 18.11 «с hdd замеры не снимать»);
#   4) GPU свободен (нет compute-процессов nvidia-smi);
#   5) master.txt virgin (444169 Б) - плотность рамочная;
#   6) паритет флагов компилятора обоих носителей (cxx_flags_parity_gate_2026-11-18.ps1,
#      кусок 2 плана: сборка без /O2 по host-C++ делает пару неинтерпретируемой - rc=3).
# Артефакт: glm/2026-11-18_session/grid16-2026-11-18.jsonl (append носителя).
# Возвраты: 0 все точки зелёные; 2 серия остановлена на точке; 3 отказ префлайта.
#
# РЕДАКЦИЯ r3 (18.11, кусок 4). Что изменено относительно r1/r2 и почему:
#   1) v2-носитель переехал: engine\build-api-v2 собран пустым по CXX-флагам и отложен в
#      engine\build-api-v2-stale-2026-11-18; чистая сборка - в worktree
#      C:\Projects\Strata-3060Ti\engine-v2\build-api-v2. Пути параметризуются.
#   2) Точки снимаются часовой меркой gpu_clocks_during_point (больше не прямой вызов
#      grid16_run): междневный сдвиг tg на неизменном exe дался pstate (decode в P3,
#      MEM 5001 против 7801), поэтому без штампа часов точка дня несопоставима.
#      Для каждой точки рядом ложится clocks-<tag>.csv.
#   3) attention выравнивается принудительно: --fa -1 на обеих ногах. Пин env не читает,
#      новая голова читает - в r1/r2 это было cuBLAS против FA-all на одной argv.
#   4) rc носителя больше не обрывает серию: у носителя rc=2 = точка не зелёная (в том
#      числе «tg ниже MIN_TG»), запись при этом в журнале есть. Обрыв на v2-r1 оставил бы
#      пару без второй пары, то есть ровно то, из-за чего r1/r2 неинтерпретируемы.
#   5) порядок точек - чередование носителей в одном съёмочном окне (pin, v2, pin, v2):
#      база берётся не из журнала другого дня.
param(
    [switch]$PreflightOnly,
    [string]$PinDir = "F:\tmp\sync1622-build-strata",
    [string]$V2Dir = "C:\Projects\Strata-3060Ti\engine-v2\build-api-v2",
    [string]$Run = "r3",
    [string]$Journal = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-19_session\grid16-2026-11-19.jsonl",
    [string]$SamplesDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-19_session"
)

$ErrorActionPreference = "Stop"
$py = "C:\Projects\Strata-3060Ti\engine\.venv\Scripts\python.exe"
$jsonl = $Journal
$model = "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
$master = "E:\tmp\master.txt"
$pinDir = $PinDir
$v2Dir = $V2Dir
# Мерка часов вместо прямого вызова носителя: она сама поднимает grid16_run, кладёт
# clocks-<tag>.csv рядом и печатает pp/tg/knofs добавленной записи.
$clocks = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\gpu_clocks_during_point_2026-11-18.py"
$samplesDir = $SamplesDir

# --- Гейт 1: окно компиляции закрыто
$busy = @(Get-Process nvcc, cl, ninja, cmake -ErrorAction SilentlyContinue)
if ($busy.Count -gt 0) {
    Write-Host "ОТКАЗ: окно компиляции открыто - активны процессы: $($busy.Name -join ', ')"; exit 3
}

# --- Гейт 2: оба носителя полные. strata_kq.dll требуют только деревья с MMQ в кэше:
# апстрим 3e26b4e15 вырезал MMQ-путь, и сборка из слитого дерева его не производит.
foreach ($d in @($pinDir, $v2Dir)) {
    if (-not (Test-Path (Join-Path $d "strata-q36.exe"))) { Write-Host "ОТКАЗ: нет strata-q36.exe в $d"; exit 3 }
    $cacheD = Join-Path $d "CMakeCache.txt"
    $mmqOn = (Test-Path $cacheD) -and ((Get-Content -LiteralPath $cacheD -Raw) -match "(?m)^STRATA_MMQ:BOOL=ON")
    if ($mmqOn -and -not (Test-Path (Join-Path $d "strata_kq.dll"))) {
        Write-Host "ОТКАЗ: дерево объявляет MMQ=ON, но strata_kq.dll отсутствует: $d"; exit 3 }
    Write-Host ("носитель {0}: strata-q36.exe на месте, MMQ в кэше: {1}" -f $d, $mmqOn)
}

# --- Гейт 3: модель на SSD (disk_of - штатная мера тома, не буква)
# Каталог detect.py переехал вместе с деревом Страты (0.2.16): tools/packaging/kit, прежний
# packaging/kit остаётся фолбэком для дерева до мержа.
$kitDir = "C:\Projects\Strata-3060Ti\engine\tools\packaging\kit"
if (-not (Test-Path (Join-Path $kitDir "detect.py"))) { $kitDir = "C:\Projects\Strata-3060Ti\engine\packaging\kit" }
if (-not (Test-Path (Join-Path $kitDir "detect.py"))) {
    Write-Host "ОТКАЗ: detect.py не найден ни в tools/packaging/kit, ни в packaging/kit"; exit 3 }
Write-Host "detect.py: $kitDir"
$diskJson = & $py -c "import sys; sys.path.insert(0, r'$kitDir'); import detect, json; d = detect.disk_of(r'$model'); print(json.dumps(d, ensure_ascii=False))"
if ($LASTEXITCODE -ne 0) { Write-Host "ОТКАЗ: disk_of не снялся"; exit 3 }
if ($diskJson -notmatch '"media": "SSD"') {
    Write-Host "ОТКАЗ: носитель модели не SSD (приказ 18.11): $diskJson"; exit 3
}
Write-Host "гейт диска: $diskJson"

# --- Гейт 4: GPU свободен от чужих замеров/нагрузки
# Класcификация по часовой мерке 18.11: nvidia-smi перечисляет в compute-apps и display-клиентов
# (notepad++.exe, SearchHost.exe) — они точку не смещают, а прежнему «любая строка = занято»
# прогон падал ложно. Блокируют только движки/мерки и фактическая загрузка карты.
$apps = @(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader 2>$null | ForEach-Object { "$_" } | Where-Object { $_.Trim() })
$blocking = @($apps | Where-Object { $_ -match '(?i)strata|llama|ggml|python|bench|probe' })
$utilLine = (nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>$null)
$memLine = (nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null)
$util = [int](("$utilLine" -replace '[^0-9]', ''))
$memUsed = [int](("$memLine" -replace '[^0-9]', ''))
if ($blocking.Count -gt 0 -or $util -gt 10 -or $memUsed -gt 1024) {
    Write-Host "ОТКАЗ: GPU занят: блокирующие=$(if ($blocking) { $blocking -join ' | ' } else { 'нет' }) util=${util}% used=${memUsed}MiB все клиенты=($($apps -join ' | '))"; exit 3
}
Write-Host ("гейт 4: GPU свободен (util=${util}%, used=${memUsed}MiB); display-клиенты не блокируют: " + $(if ($apps) { $apps -join ' | ' } else { 'нет' }))

# --- Гейт 5: master.txt virgin
if (-not (Test-Path $master) -or (Get-Item $master).Length -ne 444169) {
    Write-Host "ОТКАЗ: master.txt не virgin ($(if (Test-Path $master) { (Get-Item $master).Length } else { 'нет' }) Б, ждали 444169)"; exit 3
}

# --- Гейт 6: паритет флагов обоих носителей (без него пара неинтерпретируема)
$gate = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\cxx_flags_parity_gate_2026-11-18.ps1"
if (-not (Test-Path $gate)) { Write-Host "ОТКАЗ: нет мерки паритета $gate"; exit 3 }
foreach ($d in @($pinDir, $v2Dir)) {
    & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $gate -Tree $d
    $rcGate = $LASTEXITCODE
    if ($rcGate -ne 0) {
        Write-Host "ОТКАЗ: носитель $d не прошёл гейт паритета флагов (rc=$rcGate) - сравнение запрещено"; exit 3
    }
}

if ($PreflightOnly) { Write-Host "префлайт зелёный (шесть гейтов)"; exit 0 }

# --- Четыре точки r3: чередование носителей, каждая со своим часовым штампом
$points = @(
    @{ dir = $pinDir; tag = "grid16-pin-$Run-1" },
    @{ dir = $v2Dir;  tag = "grid16-new-$Run-1" },
    @{ dir = $pinDir; tag = "grid16-pin-$Run-2" },
    @{ dir = $v2Dir;  tag = "grid16-new-$Run-2" }
)
$before = 0
if (Test-Path $jsonl) { $before = @(Get-Content $jsonl).Count }
$rcPt = @{}
foreach ($p in $points) {
    Write-Host "=== точка $($p.tag) (exe $($p.dir)) ==="
    # --fa -1 = attention выключен на обеих ногах; --extra пробрасывает tune-комбинацию 256|8.
    # Форма с «=» обязательна: пробельную --extra "--tune" argparse отвергает
    # («expected one argument»), а backtick-перенос в PowerShell рвёт native-аргументы.
    & $py $clocks --family kat-iq4xs --window 160k --tag $p.tag --build-dir $p.dir --fa "-1" --extra=--tune "--extra=--tune-combos=256|8"
    $rc = $LASTEXITCODE
    $rcPt[$p.tag] = $rc
    Write-Host "=== $($p.tag): rc=$rc (1 = нет записи или сэмплов, 2 = носитель не зелёный) ==="
    # Серию НЕ обрывать: rc=2 на провале MIN_TG - это и есть результат, а обрыв лишает
    # пару второй пары повтором (болезнь r1/r2).
}

# --- Свод по свежим точкам: pp/tg из JSONL, не в уме
Write-Host ""
Write-Host "=== свод точек ==="
$lines = Get-Content $jsonl | Select-Object -Skip $before
$sum = @{}
foreach ($l in $lines) {
    $r = $l | ConvertFrom-Json
    if ($r.tag -notmatch "^grid16-(pin|new)-$Run-[12]$") { continue }
    $sum[$r.tag] = [pscustomobject]@{ build = $r.build; pp = $r.pp; tg = $r.tg; sha = $r.sha
                                      knobs = ($r.knobs | ConvertTo-Json -Compress) }
}
$keys = @("grid16-pin-$Run-1", "grid16-new-$Run-1", "grid16-pin-$Run-2", "grid16-new-$Run-2")
foreach ($k in $keys) {
    if (-not $sum.ContainsKey($k)) { Write-Host ("{0}: НЕТ ЗАПИСИ (rc={1})" -f $k, $rcPt[$k]); continue }
    $s = $sum[$k]
    $cf = Join-Path $samplesDir ("clocks-{0}.csv" -f $k)
    $n = if (Test-Path $cf) { @(Get-Content $cf).Count } else { 0 }
    Write-Host ("{0}: build {1} pp {2} tg {3} sha {4} knobs {5} rc {6} сэмплов часов {7}" -f `
        $k, $s.build, $s.pp, $s.tg, $s.sha, $s.knobs, $rcPt[$k], $n)
}
if ($sum.Count -ne 4) {
    Write-Host "внимание: точек в артефакте $($sum.Count) из 4 - свод неполный"
    exit 2
}
# Сопоставимость пары по часам: MEM-медиана двух ног обязана быть в одном режиме,
# иначе дельта tg снова междневная, а не кодовая.
foreach ($k in $sum.Keys) {
    $cf = Join-Path $samplesDir ("clocks-{0}.csv" -f $k)
    if (-not (Test-Path $cf)) { continue }
    & $py (Join-Path (Split-Path $clocks) "gpu_clock_state_2026-11-18.py") --csv $cf --skip-state
    Write-Host "---- (часовой разбор $k, rc=$LASTEXITCODE)"
}
# Средние по точкам считаются от $keys, а не от захардкоженных тегов r3/r4: вызов с другим
# -Run (например mq16 для пары «пин против сборки без MMQ») ронял арифметику на отсутствующих
# ключах и печатал пустую дельту как результат.
function Get-Mean([string[]] $tags, [string] $field) {
    $vals = @($tags | ForEach-Object { $sum[$_].$field } | ForEach-Object { [double]$_ })
    if ($vals.Count -eq 0) { return $null }
    return ($vals | Measure-Object -Average).Average
}
$pinTags = @("grid16-pin-$Run-1", "grid16-pin-$Run-2")
$newTags = @("grid16-new-$Run-1", "grid16-new-$Run-2")
$pinPP = Get-Mean $pinTags "pp"; $newPP = Get-Mean $newTags "pp"
$pinTG = Get-Mean $pinTags "tg"; $newTG = Get-Mean $newTags "tg"
if ($null -eq $pinPP -or $null -eq $newPP -or $pinPP -eq 0 -or $pinTG -eq 0) {
    Write-Host "средние не сняты: не хватает точек (пин pp=$pinPP новая pp=$newPP пин tg=$pinTG)"
    exit 2
}
Write-Host ("средний pp: пин {0:N1} / сборка без MMQ {1:N1} (дельта {2:N1} %)" -f `
    $pinPP, $newPP, (($newPP - $pinPP) / $pinPP * 100.0))
Write-Host ("средний tg: пин {0:N1} / сборка без MMQ {1:N1} (дельта {2:N1} %)" -f `
    $pinTG, $newTG, (($newTG - $pinTG) / $pinTG * 100.0))
Write-Host ("порог приказа 19.11 (900+ pp): сборка без MMQ {0}" -f `
    $(if ($newPP -ge 900) { "выше порога" } else { "ниже порога - вариант отката на MMQ" }))
exit 0
