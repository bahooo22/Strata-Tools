# Разводит две причины падения комплектного llama (0xC0000005):
#   CUDA: регистрация ggml-cuda.dll (много-arch, 144 МиБ) ломает процесс уже на старте
#   ЯДРО: дефект в самом дереве kit-all, CUDA ни при чём
# Прогон А: копия bin целиком (контроль: копия ведёт себя как оригинал).
# Прогон Б: та же копия БЕЗ ggml-cuda.dll (тогда сервер обязан взять CPU-бэкенд).
# Модель крошечная, -ngl 0: VRAM не требуется, конфликтов со Стратой нет.
# Вердикт: 0 = CUDA-бэкенд признан (А умер, Б жив), 1 = обе умерли (CUDA ни при чём),
# 2 = прогон не состоялся.
$ErrorActionPreference = 'Stop'
$src = 'C:\Projects\Strata-3060Ti\llama-kit\build-kit-cold\bin'
$model = 'E:\tmp\stories260K.gguf'
$workA = 'E:\tmp\kit380-bin-all'
$workB = 'E:\tmp\kit380-bin-nocuda'

if (-not (Test-Path -LiteralPath $src -PathType Container)) { Write-Host "[NOT MEASURED] нет $src"; exit 2 }
if (-not (Test-Path -LiteralPath $model -PathType Leaf)) { Write-Host "[NOT MEASURED] нет $model"; exit 2 }

foreach ($d in @($workA, $workB)) {
    if (Test-Path -LiteralPath $d) { Remove-Item -LiteralPath $d -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
# Только dll движка llama: cuda-библиотеки комплекта (cublas*) в копии не нужны, но в прогоне А
# они остаются, чтобы копия не отличалась от оригинала ничем, кроме каталога.
$keep = @('llama-server.exe', 'llama-server-impl.dll', 'llama.dll', 'llama-common.dll',
          'ggml.dll', 'ggml-base.dll', 'ggml-cpu.dll', 'ggml-cuda.dll', 'mtmd.dll')
foreach ($f in $keep) {
    $p = Join-Path $src $f
    if (-not (Test-Path -LiteralPath $p)) { Write-Host "[NOT MEASURED] в сборке нет $f"; exit 2 }
    Copy-Item -LiteralPath $p -Destination $workA -Force
    Copy-Item -LiteralPath $p -Destination $workB -Force
}
Remove-Item -LiteralPath (Join-Path $workB 'ggml-cuda.dll') -Force
Write-Host "копия A: $((Get-ChildItem $workA).Count) файлов (с ggml-cuda)"
Write-Host "копия B: $((Get-ChildItem $workB).Count) файлов (без ggml-cuda)"

function Invoke-Run([string]$Dir, [int]$Port, [string]$Tag) {
    $exe = Join-Path $Dir 'llama-server.exe'
    $outF = "E:\tmp\kit380-$Tag.out.txt"
    $errF = "E:\tmp\kit380-$Tag.err.txt"
    $rl = @('-m', $model, '--ctx-size', '512', '-ngl', '0', '--host', '127.0.0.1',
            '--port', "$Port", '--threads', '8')
    Write-Host ''
    Write-Host "== $Tag : $($rl -join ' ') =="
    $p = Start-Process -FilePath $exe -ArgumentList $rl -WorkingDirectory $Dir `
        -RedirectStandardOutput $outF -RedirectStandardError $errF -PassThru -WindowStyle Hidden
    if ($null -eq $p -or -not $p.Id) { Write-Host '  [NOT MEASURED] процесс не запущен'; return $null }
    $alive = -not $p.WaitForExit(120000)
    if ($alive) {
        $props = $null
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/props" -UseBasicParsing -TimeoutSec 10
            $j = $r.Content | ConvertFrom-Json
            $props = "n_ctx=$($j.n_ctx) model='$($j.model_path)'"
        } catch { $props = "/props не ответил: $($_.Exception.GetType().Name)" }
        $page = $null
        try {
            $g = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 10
            $isHtml = ([string]$g.Headers['Content-Type']) -match 'text/html'
            $page = "GET / код=$($g.StatusCode) type='$($g.Headers['Content-Type'])' HTML=$isHtml длина=$($g.RawContentLength)"
        } catch { $page = "GET / не удался: $($_.Exception.Message)" }
        try { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } catch {}
        Write-Host "  ЖИВОЙ через 120 c"
        Write-Host "  $props"
        Write-Host "  $page"
        return @{ tag = $Tag; alive = $true; code = 'n/a'; html = ($page -match 'HTML=True') }
    }
    $code = $p.ExitCode
    $err = @(Get-Content -LiteralPath $errF -ErrorAction SilentlyContinue)
    Write-Host "  УМЕР код=$code, строк stderr=$($err.Count)"
    foreach ($l in ($err | Select-Object -Last 3)) { Write-Host "    | $l" }
    return @{ tag = $Tag; alive = $false; code = $code; html = $false }
}

$a = Invoke-Run -Dir $workA -Port 8121 -Tag 'all-cuda'
if ($null -eq $a) { Write-Host '[NOT MEASURED] прогон А не состоялся'; exit 2 }
$b = Invoke-Run -Dir $workB -Port 8122 -Tag 'nocuda'
if ($null -eq $b) { Write-Host '[NOT MEASURED] прогон Б не состоялся'; exit 2 }

Write-Host ''
Write-Host '=== сводка ==='
foreach ($r in @($a, $b)) {
    Write-Host ("  {0,-9} жив={1,-6} код={2,-14} HTML={3}" -f $r.tag, $r.alive, $r.code, $r.html)
}
if (-not $a.alive) {
    Write-Host '  контроль A краснеет, как оригинал: копия ничего не смягчила'
} else {
    Write-Host '  [FAIL] контроль A выжил в копии, но умерал в dist - сравнение некорректно'
    exit 2
}
if ($b.alive) {
    if ($b.html) {
        Write-Host 'ВЫВОД: без ggml-cuda.dll сервер жив и отдаёт встроенный UI - дефект в CUDA-бэкенде'
    } else {
        Write-Host 'ВЫВОД: без ggml-cuda.dll сервер жив, но UI не отдан - отдельная находка по LLAMA_UI'
    }
    exit 0
}
Write-Host 'ВЫВОД: умер и без ggml-cuda.dll - CUDA-бэкенд ни при чём, дефект в самом дереве kit-all'
exit 1
