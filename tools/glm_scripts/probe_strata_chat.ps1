# Acceptance probe for the Strata chat server (config strata-hauhaucs.json).
# Checks the routes the user needs and proves the load gate holds while another model is running.
# Usage: probe_strata_chat.ps1 [-Port 8080] [-SkipChat]
param([int]$Port = 8080, [switch]$SkipChat)

$ErrorActionPreference = 'Continue'
$base = "http://127.0.0.1:$Port"

function Probe([string]$label, [scriptblock]$body) {
  try {
    $r = & $body
    "{0,-22} OK   {1}" -f $label, ($r -replace '\s+', ' ')
  } catch {
    $resp = $_.Exception.Response
    if ($resp) {
      $code = [int]$resp.StatusCode
      $text = (New-Object System.IO.StreamReader($resp.GetResponseStream())).ReadToEnd()
      "{0,-22} HTTP {1} {2}" -f $label, $code, ($text -replace '\s+', ' ').Substring(0, [Math]::Min(220, ($text -replace '\s+', ' ').Length))
    } else {
      "{0,-22} FAIL {1}" -f $label, $_.Exception.Message
    }
  }
}

# the server binds the port before the model loads, so /health answers while unloaded
$ready = $null
for ($i = 0; $i -lt 20; $i++) {
  try { $ready = Invoke-RestMethod "$base/health" -TimeoutSec 2; break } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $ready) { "server did not answer /health within 10 s"; exit 1 }

Probe 'GET /health' { $ready | ConvertTo-Json -Compress }
Probe 'GET /v1/models' { (Invoke-RestMethod "$base/v1/models" -TimeoutSec 5) | ConvertTo-Json -Compress -Depth 5 }
Probe 'GET / (chat page)' {
  $r = Invoke-WebRequest "$base/" -UseBasicParsing -TimeoutSec 5
  "status={0} bytes={1} title={2}" -f $r.StatusCode, $r.RawContentLength, ([regex]::Match($r.Content, '<title>(.*?)</title>').Groups[1].Value)
}

if (-not $SkipChat) {
  $payload = @{ model = 'probe'; messages = @(@{ role = 'user'; content = 'say ok' }); max_tokens = 4 } | ConvertTo-Json -Depth 5
  Probe 'POST /v1/chat/completions' {
    Invoke-RestMethod "$base/v1/chat/completions" -Method Post -ContentType 'application/json' -Body $payload -TimeoutSec 90
  }
}

$os = Get-CimInstance Win32_OperatingSystem
$ram = Get-Process python, strata-q36 -ErrorAction SilentlyContinue | Measure-Object -Property WorkingSet64 -Sum
"after: freeRAM={0:N1} GiB  python+engine RAM={1:N1} GiB  procs={2}" -f ($os.FreePhysicalMemory / 1MB), ($ram.Sum / 1GB), $ram.Count
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
