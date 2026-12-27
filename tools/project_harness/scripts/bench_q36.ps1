param(
    [int]$Ctx = 2048,
    [int]$Chunk = 256,
    [int]$Mtp = 0,
    [int]$Threads = 0,
    [int]$Pp = 128,
    [int]$Tg = 16,
    [string]$Tag = "base",
    [switch]$MmqOff
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$engine = Join-Path (Split-Path -Parent $PSScriptRoot) "..\engine\build\strata-q36.exe"
$model = "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
$cuda = "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\x64"
$logDir = Join-Path $repo "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("bench-{0}-{1:yyyyMMdd-HHmmss}.log" -f $Tag, (Get-Date))

if (-not (Test-Path $engine)) { throw "engine not found: $engine" }
if (-not (Test-Path $model)) { throw "model not found: $model" }
$env:PATH = "$cuda;$env:PATH"
if ($MmqOff) { $env:STRATA_MMQ_KQ = "0" } else { Remove-Item Env:STRATA_MMQ_KQ -ErrorAction SilentlyContinue }

$args = @("--model", $model, "--max-context", $Ctx, "--chunk", $Chunk, "--no-graph",
          "--batch", 1, "--mtp", $Mtp,
          "--bench-pp", $Pp, "--bench-tg", $Tg)
if ($Threads -gt 0) { $args += @("--cpu-threads", $Threads) }
Write-Host ("run: {0} {1}" -f $engine, ($args -join " "))
& $engine @args 2>&1 | Tee-Object -FilePath $log
Write-Host "log: $log"
