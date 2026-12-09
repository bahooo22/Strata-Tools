# Укладка и приёмка готовых серверов в C:\Projects\Strata-3060Ti\bin\ (Шаг 7, шесть пунктов).
# Режимы: -Lay (снимок прежнего bin/, затем укладка 13 файлов из ног) и -Verify (шесть пунктов мерками).
# Вывод - файл UTF-8: консоль PowerShell печатает кириллицу в OEM.
param(
    [switch]$Lay,
    [switch]$Verify,
    [string]$BuildDir = 'C:\Projects\Strata-3060Ti\engine\build-kit-knob5',
    [string]$LlamaBin = 'F:\tmp\merge-build-llama\bin',
    [string]$Measure = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-knob5',
    [string]$Cfg = 'E:\tmp\knob5-live-cfg.json'
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()

$R = 'C:\Projects\Strata-3060Ti'
$Bin = Join-Path $R 'bin'
$Rep = if ($Lay) { 'E:\tmp\knob5_bin_lay.txt' } else { 'E:\tmp\knob5_bin_accept.txt' }
$SnapDir = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-17_session'
$STRATA = @('strata.exe', 'strata-q36.exe', 'strata_kq.dll')
$LLAMA = @('llama-server.exe', 'llama-server-impl.dll', 'llama.dll', 'llama-common.dll', 'mtmd.dll',
           'ggml.dll', 'ggml-base.dll', 'ggml-cpu.dll', 'ggml-cuda.dll')
$KEEP = @('cublas64_13.dll', 'cublasLt64_13.dll')   # рантайм CUDA, в bin/ лежит с 28.10, источник - не эти две ноги

function Sha([string]$p) { (Get-FileHash $p -Algorithm SHA256).Hash.Substring(0, 16) }
function Add($l, $s) { [void]$l.Add([string]$s) }

# ---------- режим -Lay ----------
if ($Lay) {
  $stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
  $lines = [Collections.Generic.List[string]]::new()
  Add $lines '== снимок прежнего bin/ (носитель возврата) =='
  $old = @(Get-ChildItem $Bin -File)
  $eng = (& git -C (Join-Path $R 'engine') rev-parse --short HEAD).Trim()
  $llh = (& git -C (Join-Path $R 'llama.cpp') rev-parse --short HEAD).Trim()
  $snapObj = [ordered]@{ captured = $stamp; note = ('bin/ перед укладкой ног с голов engine ' + $eng + ' / llama ' + $llh); files = @() }
  foreach ($f in $old) { $snapObj.files += [ordered]@{ name = $f.Name; bytes = $f.Length; sha256 = (Get-FileHash $f.FullName -Algorithm SHA256).Hash } }
  $snapPath = Join-Path $SnapDir ("bin-snapshot-before-knob5-" + $stamp + ".json")
  [IO.File]::WriteAllText($snapPath, ($snapObj | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))
  Add $lines ('снимок: ' + $snapPath + ' ; файлов ' + $old.Count + ' ; всего Б ' + (($old | Measure-Object Length -Sum).Sum))

  Add $lines '== укладка =='
  foreach ($n in $STRATA) {
    $src = Join-Path $BuildDir $n
    if (-not (Test-Path $src)) { Add $lines ('НЕТ ИСТОЧНИКА: ' + $src); continue }
    Copy-Item $src (Join-Path $Bin $n) -Force
    $a = Get-Item $src; $b = Get-Item (Join-Path $Bin $n)
    Add $lines ($n + ': ' + $a.Length + ' Б -> ' + $b.Length + ' Б , sha16 ' + (Sha $src) + ' -> ' + (Sha $b.FullName))
  }
  foreach ($n in $LLAMA) {
    $src = Join-Path $LlamaBin $n
    if (-not (Test-Path $src)) { Add $lines ('НЕТ ИСТОЧНИКА: ' + $src); continue }
    Copy-Item $src (Join-Path $Bin $n) -Force
    Add $lines ($n + ': ' + (Get-Item $src).Length + ' Б , sha16 ' + (Sha $src))
  }
  foreach ($n in $KEEP) { Add $lines ($n + ': не переукладывается (источник не эти ноги), sha16 ' + (Sha (Join-Path $Bin $n))) }

  $engFull = (& git -C (Join-Path $R 'engine') rev-parse HEAD).Trim()
  $llFull = (& git -C (Join-Path $R 'llama.cpp') rev-parse HEAD).Trim()
  $files = @(Get-ChildItem $Bin -File | Where-Object Name -ne ('VERSION-2026-11-17.txt'))
  $ver = @(
    ('engine main = ' + $engFull),
    ('llama master = ' + $llFull),
    ('bin файлов = ' + $files.Count + ', байтов = ' + (($files | Measure-Object Length -Sum).Sum)),
    ('укладка = ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ' , strata-нога = build-kit-knob5 (холодная), llama-нога = merge-build-llama (голова не менялась)')
  )
  [IO.File]::WriteAllLines((Join-Path $Bin 'VERSION-2026-11-17.txt'), $ver, [Text.UTF8Encoding]::new($false))
  Add $lines ('VERSION: ' + ($ver -join ' // '))
  [IO.File]::WriteAllLines($Rep, $lines, [Text.UTF8Encoding]::new($true))
  Write-Output ('укладка записана в ' + $Rep)
  exit 0
}

# ---------- режим -Verify: шесть пунктов ----------
$L = [Collections.Generic.List[string]]::new()
Add $L ('время приёмки: ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))

# 1. build-measure: commit / branch / dirty_paths по ногам
Add $L '== пункт 1: build-measure =='
$mPath = Join-Path $Measure 'build-measure.partial.json'
if (-not (Test-Path $mPath)) { $mPath = Join-Path $Measure 'build-measure.json' }
Add $L ('носитель меры: ' + $mPath + ' (' + (Get-Item $mPath).Length + ' Б)')
$j = Get-Content $mPath -Raw -Encoding UTF8 | ConvertFrom-Json
$s = $j.engines.strata
Add $L ('strata: commit=' + $s.commit + ' branch=' + $s.branch + ' dirty_paths=' + $s.dirty_paths +
        ' build_s=' + $s.build_s + ' build_kind=' + $s.build_kind + ' компиляций=' + $s.build_compiles +
        ' линковок=' + $s.build_links + ' объектов до прогона=' + $s.prebuilt_objects)
Add $L ('  head engine сейчас = ' + (& git -C (Join-Path $R 'engine') rev-parse --short HEAD).Trim() +
        ' ; совпадение = ' + (($s.commit) -eq (& git -C (Join-Path $R 'engine') rev-parse --short HEAD).Trim()))
$lmPath = 'C:\Projects\Strata-3060Ti\dist\gpu-infer-kit-merge\build-measure.json'
$lj = Get-Content $lmPath -Raw -Encoding UTF8 | ConvertFrom-Json
$ll2 = $lj.engines.llama
Add $L ('llama (NOT rebuilt in this pass, мера прогона 18:49): commit=' + $ll2.commit + ' branch=' + $ll2.branch +
        ' dirty_paths=' + $ll2.dirty_paths + ' build_s=' + $ll2.build_s + ' build_kind=' + $ll2.build_kind)
Add $L ('  head llama сейчас = ' + (& git -C (Join-Path $R 'llama.cpp') rev-parse --short HEAD).Trim() +
        ' ; совпадение = ' + (($ll2.commit) -eq (& git -C (Join-Path $R 'llama.cpp') rev-parse --short HEAD).Trim()))
Add $L ('  ggml_dir меры = ' + $j.ggml_dir + ' , cuda = ' + $j.cuda + ' , archs = ' + ($j.archs -join ';'))

# 2. состав bin/
Add $L '== пункт 2: состав bin/ =='
$all = @(Get-ChildItem $Bin -File)
$bins = @($all | Where-Object { $_.Name -notlike 'VERSION-*' })
Add $L ('бинарных файлов = ' + $bins.Count + ' ; всего Б = ' + (($bins | Measure-Object Length -Sum).Sum) +
        ' ; текстовых = ' + ($all.Count - $bins.Count))
$want = $STRATA + $LLAMA + $KEEP
foreach ($n in $want) { if (-not (Test-Path (Join-Path $Bin $n))) { Add $L ('  НЕТ: ' + $n) } }
Add $L ('  лишних против эталонного набора = ' + (@($bins | Where-Object { $_.Name -notin $want }).Count))
$paths = @(Get-ChildItem $Bin -File -Include '*.json', '*.txt' -Recurse)
$hitsTxt = 0
foreach ($f in $paths) {
  $t = Get-Content $f.FullName -Raw
  foreach ($m in ([regex]::Matches($t, '(?i)[A-Z]:\\(Users|Program Files|Projects|tmp)'))) { $hitsTxt++; Add $L ('  машинный путь в ' + $f.Name + ': ' + $m.Value) }
}
Add $L ('  машинных путей в уложенных *.json/*.txt = ' + $hitsTxt)

# 3. байты против источников
Add $L '== пункт 3: sha256 bin/ против источников =='
$ok3 = 0; $bad3 = 0
foreach ($n in $STRATA) {
  $a = Sha (Join-Path $BuildDir $n); $b = Sha (Join-Path $Bin $n)
  if ($a -eq $b) { $ok3++ } else { $bad3++; Add $L ('  РАСХОЖДЕНИЕ ' + $n + ': ' + $a + ' <> ' + $b) }
  Add $L ('  ' + $n + ' ' + (Get-Item (Join-Path $Bin $n)).Length + ' Б sha16=' + $b)
}
foreach ($n in $LLAMA) {
  $a = Sha (Join-Path $LlamaBin $n); $b = Sha (Join-Path $Bin $n)
  if ($a -eq $b) { $ok3++ } else { $bad3++; Add $L ('  РАСХОЖДЕНИЕ ' + $n + ': ' + $a + ' <> ' + $b) }
  Add $L ('  ' + $n + ' ' + (Get-Item (Join-Path $Bin $n)).Length + ' Б sha16=' + $b)
}
foreach ($n in $KEEP) { Add $L ('  ' + $n + ' ' + (Get-Item (Join-Path $Bin $n)).Length + ' Б sha16=' + (Sha (Join-Path $Bin $n)) + ' (не переуложен)') }
Add $L ('  совпало = ' + $ok3 + ' , расхождений = ' + $bad3)

# 4. флаги и маркеры в уложенных носителях (гейт 24/5 из плана)
Add $L '== пункт 4: маркеры (24 strata / 5 llama) и строки флагов в bin/ =='
$pm = 'C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\patch_markers.py'
$scan = 'E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts\knob5_flag_scan_2026-11-17.py'
$exe = Join-Path $Bin 'strata-q36.exe'
function Measure-Markers([string]$Engine, [string[]]$Files, [string]$OutJson) {
  $argvM = @('-X', 'utf8', $pm, '--engine', $Engine)
  foreach ($f in $Files) { $argvM += @('--bin', $f) }
  $argvM += @('--out', $OutJson)
  $r = & python @argvM 2>&1
  Add $L ('  rc patch_markers(' + $Engine + ') = ' + $LASTEXITCODE)
  foreach ($x in @($r)) { Add $L ('  | ' + $x) }
  if (Test-Path $OutJson) {
    $mj = Get-Content $OutJson -Raw -Encoding UTF8 | ConvertFrom-Json
    Add $L ('  мера: маркеров ' + $mj.markers_found + '/' + $mj.markers_total +
            ' , пропавших = ' + @($mj.markers_missing).Count +
            ' , коммитов с подтверждённым маркером = ' + $mj.commits_covered + '/' + $mj.commits_with_marker +
            ' , носители = ' + (($mj.carriers | ForEach-Object { $_ }) -join ',') + ' , result = ' + $mj.result)
    foreach ($b in $mj.binaries) { Add $L ('    бинарник меры: ' + $b.name + ' , ' + $b.bytes + ' Б') }
  } else { Add $L ('  МЕРЫ НЕТ: ' + $OutJson) }
}
if (Test-Path $pm) {
  Measure-Markers 'strata' @($exe, (Join-Path $Bin 'strata.exe')) 'E:\tmp\knob5_markers-bin-strata.json'
  Measure-Markers 'llama' @((Join-Path $Bin 'ggml-base.dll'), (Join-Path $Bin 'ggml-cuda.dll'), (Join-Path $Bin 'llama.dll')) 'E:\tmp\knob5_markers-bin-llama.json'
} else { Add $L ('  НОСИТЕЛЯ МАРКЕРОВ НЕТ: ' + $pm) }
if (Test-Path $scan) {
  $r5 = & python -X utf8 $scan $exe 2>&1
  Add $L ('  rc мерки строк флагов = ' + $LASTEXITCODE)
  foreach ($x in @($r5)) { Add $L ('  | ' + $x) }
} else { Add $L ('  МЕРКИ СТРОК ФЛАГОВ НЕТ: ' + $scan) }

# 5. следы в головах
Add $L '== пункт 5: следы в головах =='
foreach ($d in 'engine', 'llama.cpp', 'harness') {
  $st = @(& git -C (Join-Path $R $d) status --porcelain)
  Add $L ('  ' + $d + ': строк = ' + $st.Count)
  foreach ($x in $st) { Add $L ('    ' + $x) }
}

# 6. ggml-дерево и метка компиляции
Add $L '== пункт 6: ggml-дерево strata-ноги и метка сборки =='
$gg = $j.ggml_dir
$inst = @(Get-ChildItem -Recurse -Path (Join-Path $gg 'ggml\src\ggml-cuda') -Filter 'mmq-instance-*.cu' -ErrorAction SilentlyContinue)
$q2 = @($inst | Where-Object Name -eq 'mmq-instance-q2_k.cu')
$prec = @(Get-ChildItem -Recurse -Path $gg -Include '*.cu', '*.cuh' -File -ErrorAction SilentlyContinue |
  Where-Object { (Get-Content $_.FullName -Raw) -match 'prec_src1' })
Add $L ('  ggml_dir = ' + $gg)
Add $L ('  инстансов mmq = ' + $inst.Count + ' , q2_k = ' + $q2.Count + ' , prec_src1 = ' + $prec.Count)
Add $L ('  build_kind = ' + $s.build_kind + ' , компиляций = ' + $s.build_compiles + ' , линковок = ' + $s.build_links)
$elf = Join-Path $Measure 'elf-proof.json'
if (-not (Test-Path $elf)) { $elf = Join-Path $Measure 'elf-proof.partial.json' }
if (Test-Path $elf) {
  $ej = Get-Content $elf -Raw -Encoding UTF8 | ConvertFrom-Json
  $n4 = @($ej.binaries | Where-Object { $_.label -like 'strata*' })
  Add $L ('  elf-proof: носитель = ' + (Split-Path $elf -Leaf) + ' ; бинарников strata = ' + $n4.Count)
  foreach ($b in $n4) {
    Add $L ('    ' + $b.label + ' ' + $b.bytes + ' Б , written_by_this_run = ' + $b.written_by_this_run +
            ' , cubin_archs = ' + (($b.cubin_archs) -join ';') + ' , по archs: ' + (($b.PSObject.Properties['proven_by'].Value.PSObject.Properties | ForEach-Object { $_.Name + '=' + $_.Value }) -join ';'))
  }
} else { Add $L ('  elf-proof нет: ' + $elf) }

# 7. живость обеих ног из bin/
Add $L '== пункт 7 (живость, вне шести): llama-server --version и гейт 4k =='
$v = & (Join-Path $Bin 'llama-server.exe') '--version' 2>&1
Add $L ('  rc llama-server --version = ' + $LASTEXITCODE)
foreach ($x in @($v | Select-Object -First 3)) { Add $L ('  | ' + $x) }
Add $L '  (живой прогон Страты отдельной меркой live_strata.py - см. knob5_live.txt)'
[IO.File]::WriteAllLines($Rep, $L, [Text.UTF8Encoding]::new($true))
Write-Output ('приёмка записана в ' + $Rep)
