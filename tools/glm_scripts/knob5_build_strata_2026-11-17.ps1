# Носитель окна компиляции strata-ноги для Шага 7 (головы engine 6d81f011a, llama 49a5e3c3d).
# ХОЛОДНЫЙ прогон в НОВЫЙ каталог engine\build-kit-knob5: прежний кэш build-kit-portable (5,4 ГиБ)
# не трогается, потому что на нём стоят очереди соседних диалогов, и только холодная нога даёт
# честную метку build_kind (пункт 6 приёмки), а не «частичную сборку».
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()

$R = 'C:\Projects\Strata-3060Ti'
$Kit = Join-Path $R 'engine\packaging\kit\ci\build_kit.ps1'
$Pwsh = 'C:\Program Files\PowerShell\7\pwsh.exe'
$OutDir = Join-Path $R 'dist\gpu-infer-kit-knob5'
$BuildDir = Join-Path $R 'engine\build-kit-knob5'
$Ggml = Join-Path $R 'engine\third_party\strata-llama'
$Log = 'E:\tmp\knob5_build_strata.log'
$Self = 'E:\tmp\knob5_build_selftest.log'
$Rep = 'E:\tmp\knob5_build_report.txt'

function Add($list, $s) { [void]$list.Add([string]$s) }
$lines = [Collections.Generic.List[string]]::new()

# ---------- префлайт: двери, за которые нельзя входить грязными руками ----------
Add $lines '== префлайт =='
Add $lines ('engine HEAD = ' + (& git -C (Join-Path $R 'engine') rev-parse --short HEAD).Trim())
Add $lines ('engine status строк = ' + @(& git -C (Join-Path $R 'engine') status --porcelain).Count)
Add $lines ('llama HEAD = ' + (& git -C (Join-Path $R 'llama.cpp') rev-parse --short HEAD).Trim())
Add $lines ('движков в памяти = ' + @(Get-Process strata-q36, strata, llama-server -ErrorAction SilentlyContinue).Count)
Add $lines ('LISTENING 8095/8082/8081/8087 = ' + ( @(8095, 8082, 8081, 8087 | ForEach-Object {
  @(Get-NetTCPConnection -LocalPort $_ -State Listen -ErrorAction SilentlyContinue).Count }) -join '/'))
Add $lines ('gpu.used = ' + (& nvidia-smi --query-gpu=memory.used --format=csv,noheader).Trim())
foreach ($v in 'STRATA_Q36_FA_LAYER', 'STRATA_Q36_SUPER_CHUNK', 'STRATA_Q36_FA_TILE', 'STRATA_Q36_PINNED_LAYERS', 'STRATA_Q36_READ_WINDOWS') {
  Add $lines ('env ' + $v + ' = [' + [Environment]::GetEnvironmentVariable($v) + ']')
  Remove-Item ("Env:\" + $v) -ErrorAction SilentlyContinue
}
$inst = @(Get-ChildItem -Recurse -Path (Join-Path $Ggml 'ggml\src\ggml-cuda') -Filter 'mmq-instance-*.cu' -ErrorAction SilentlyContinue)
$q2 = @($inst | Where-Object Name -eq 'mmq-instance-q2_k.cu')
$prec = @(Get-ChildItem -Recurse -Path $Ggml -Include '*.cu', '*.cuh' -File -ErrorAction SilentlyContinue |
  Where-Object { (Get-Content $_.FullName -Raw) -match 'prec_src1' })
Add $lines ('гейт ggml: инстансов mmq = ' + $inst.Count + ' , q2_k = ' + $q2.Count + ' , prec_src1 = ' + $prec.Count)
if ($inst.Count -ne 22 -or $q2.Count -ne 1 -or $prec.Count -ne 0) {
  Add $lines 'ПРЕФЛАЙТ НЕ ЗЕЛЁНЫЙ: состав ggml-дерева не тот, прогон не запускается.'
  [IO.File]::WriteAllLines($Rep, $lines, [Text.UTF8Encoding]::new($true))
  Write-Output 'abort: ggml gate red'; exit 2
}
if (Test-Path $BuildDir) { Add $lines ('каталог сборки УЖЕ есть: ' + $BuildDir + ' — прогон не запускается, чтобы не смешивать метку холодности');
  [IO.File]::WriteAllLines($Rep, $lines, [Text.UTF8Encoding]::new($true)); exit 2 }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Add $lines ('свободно на C: = ' + [math]::Round((Get-PSDrive C).Free / 1GB, 1) + ' ГиБ')

# ---------- шаг 1: саботаж-контроли оснастки до реального входа ----------
Add $lines '== build_kit.ps1 -SelfTest =='
$t0 = Get-Date
$o = & $Pwsh -NoProfile -ExecutionPolicy Bypass -File $Kit -SelfTest 2>&1
$rcSelf = $LASTEXITCODE
($o | Out-String) | Out-File -Encoding utf8 $Self
Add $lines ('rc_selftest = ' + $rcSelf + ' , строк вывода = ' + @($o).Count + ' , длительность = ' + [math]::Round(((Get-Date) - $t0).TotalSeconds, 1) + ' с')
if ($rcSelf -ne 0) {
  Add $lines 'САМОТЕСТ УПАЛ: прогон не запускается.'
  [IO.File]::WriteAllLines($Rep, $lines, [Text.UTF8Encoding]::new($true))
  Write-Output 'abort: selftest red'; exit 1
}

# ---------- шаг 2: холодная strata-нога ----------
Add $lines '== strata-нога, холодный прогон =='
$argv = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $Kit,
  '-Engines', 'strata', '-Arch', '86;89;120',
  '-StrataSrc', (Join-Path $R 'engine'), '-StrataBuildDir', $BuildDir,
  '-GgmlDir', $Ggml,
  '-Cuda', 'F:\CUDA\cuda-13.3',
  '-Vs', 'F:\Program Files\Microsoft Visual Studio\18\Professional',
  '-Out', $OutDir)
Add $lines ('аргументы: ' + ($argv -join ' '))
$t1 = Get-Date
$o2 = & $Pwsh @argv 2>&1
$rc = $LASTEXITCODE
($o2 | Out-String) | Out-File -Encoding utf8 $Log
$dt = [math]::Round(((Get-Date) - $t1).TotalSeconds, 1)
Add $lines ('rc_build = ' + $rc + ' , длительность прогона = ' + $dt + ' с , строк вывода = ' + @($o2).Count)
Add $lines ('лог: ' + $Log + ' (' + (Get-Item $Log).Length + ' Б)')
$meas = Join-Path $OutDir 'build-measure.partial.json'
$meas2 = Join-Path $OutDir 'build-measure.json'
foreach ($m in $meas, $meas2) { if (Test-Path $m) { Add $lines ('мера: ' + $m + ' (' + (Get-Item $m).Length + ' Б)') } }
foreach ($f in 'strata.exe', 'strata-q36.exe', 'strata_kq.dll') {
  $p = Join-Path $BuildDir $f
  if (Test-Path $p) { $fi = Get-Item $p; Add $lines ('выход: ' + $f + ' ' + $fi.Length + ' Б ' + $fi.LastWriteTime.ToString('MM-dd HH:mm:ss')) }
  else { Add $lines ('выход НЕТ: ' + $f) }
}
Add $lines ('хвост лога: ' + ((@($o2) | Select-Object -Last 12) -join ' | '))
[IO.File]::WriteAllLines($Rep, $lines, [Text.UTF8Encoding]::new($true))
Write-Output ('готово: rc_build=' + $rc + ' отчёт ' + $Rep)
exit $rc
