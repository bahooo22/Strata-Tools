param(
    [int]$Port = 8081,
    [int]$WaitHours = 8,
    [string]$Model = "D:\Strata\models\coder30b\Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated.i1-Q4_K_M.gguf",
    [int]$NcpuMoe = 40,
    [string]$OutDir = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-10-28_session\logs"
)
# Waits until nothing listens on $Port, then starts llama-server with the coder and
# measures prefill/decode via /completion timings, checks a tool call, stops it.
$ErrorActionPreference = "Stop"
$server = "E:\eXample\Documents\Source\Github\Fork\Strata\third_party\llama.cpp\build\bin\llama-server.exe"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$log = Join-Path $OutDir "coder-32k-bench.log"
$err = Join-Path $OutDir "coder-32k-bench.err.log"
$res = Join-Path $OutDir "coder-32k-result.txt"

function Port-Busy([int]$p) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect("127.0.0.1", $p); $true } catch { $false } finally { $c.Close() }
}

$deadline = (Get-Date).AddHours($WaitHours)
$freeChecks = 0
while ((Get-Date) -lt $deadline) {
    if (Port-Busy $Port) { $freeChecks = 0; Start-Sleep -Seconds 30; continue }
    $freeChecks++
    if ($freeChecks -ge 2) { break }   # two checks 30 s apart: the port is really free
    Start-Sleep -Seconds 30
}
if ((Get-Date) -ge $deadline) { "timeout: port still busy" | Out-File $res; exit 0 }

$env:PATH = "F:\CUDA\cuda-13.3\bin;$env:PATH"
$srvArgs = @("-m", $Model, "-ngl", "99", "--load-mode", "none", "--n-cpu-moe", "$NcpuMoe",
          "-c", "32768", "-np", "1", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
          "-ub", "512", "-b", "2048", "-t", "6", "-tb", "8", "--tools", "all",
          "--host", "127.0.0.1", "--port", "$Port")
$sw = Get-Date
$proc = Start-Process -FilePath $server -ArgumentList $srvArgs -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $log -RedirectStandardError $err
"started pid=$($proc.Id) at $(Get-Date -Format o)" | Out-File $res

$ready = $false
for ($i = 0; $i -lt 240; $i++) {
    if ($proc.HasExited) { break }
    try {
        $h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
        if ($h.status -eq "ok") { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 2
}
if (-not $ready) {
    "NOT READY after 480 s; see $err" | Out-File $res -Append
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
    exit 0
}
"model loaded in $([int]((Get-Date)-$sw).TotalSeconds) s" | Out-File $res -Append

function Complete([string]$prompt, [int]$n) {
    $body = @{ prompt = $prompt; n_predict = $n; temperature = 0 } | ConvertTo-Json
    Invoke-RestMethod -Uri "http://127.0.0.1:$Port/completion" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 600
}
try {
    $null = Complete "Hello" 16          # warm-up
    $r = Complete "Write a short Python function that adds two numbers." 256
    $pp = $r.timings.prompt_per_second
    $tg = $r.timings.predicted_per_second
    "pp=$([math]::Round($pp,2)) tok/s tg=$([math]::Round($tg,2)) tok/s (n_predict=256)" | Out-File $res -Append
} catch { "bench failed: $_" | Out-File $res -Append }

try {
    $tools = @(@{ type = "function"; function = @{
        name = "read_file"; description = "Read a file from disk";
        parameters = @{ type = "object"; properties = @{ path = @{ type = "string" } }; required = @("path") } } })
    $body = @{ messages = @(@{ role = "user"; content = "Read the file README.md in D:\Strata and tell me its first line." });
               tools = $tools; max_tokens = 128; temperature = 0 } | ConvertTo-Json -Depth 8
    $tc = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/chat/completions" -Method Post `
        -ContentType "application/json" -Body $body -TimeoutSec 600
    $calls = $tc.choices[0].message.tool_calls
    if ($calls) { "tool_call: " + ($calls | ConvertTo-Json -Depth 6 -Compress) | Out-File $res -Append }
    else { "tool_call: none" | Out-File $res -Append }
} catch { "tool test failed: $_" | Out-File $res -Append }

$vram = nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
"vram: $vram" | Out-File $res -Append
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
"done" | Out-File $res -Append
