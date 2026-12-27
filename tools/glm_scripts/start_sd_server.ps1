$ErrorActionPreference = "Stop"
$exe = "C:\Projects\Strata-3060Ti\sd.cpp\build\bin\sd-server.exe"
$out = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-12_session\video\sd-server.log"
$err = "E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-12_session\video\sd-server.log.err"
$env:SD_FFMPEG_PATH = "C:\ffmpeg\bin\ffmpeg.exe"
$srvArgs = @("--listen-ip", "127.0.0.1", "--port", "8767",
  "--diffusion-model", "D:/Strata/video/minimax/minimax_h3_fl2va_pruned-Q4_K_M.gguf",
  "--vae", "D:/Strata/video/minimax/vae/minimax_h3_video_vae_fp16.safetensors",
  "--audio-vae", "D:/Strata/video/minimax/vae/minimax_h3_audio_vae_fp32.safetensors",
  "--llm", "C:/Strata/video/minimax/Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf",
  "--backend", "te=cpu")
try {
  $p = Start-Process -FilePath $exe -ArgumentList $srvArgs -RedirectStandardOutput $out -RedirectStandardError $err -PassThru -WindowStyle Hidden
  "started pid=$($p.Id)"
  Start-Sleep -Seconds 12
  $alive = Get-Process -Id $p.Id -ErrorAction SilentlyContinue
  if ($alive) { "ALIVE pid=$($p.Id) cpu=$($alive.CPU)" } else { "DIED exit=$($p.ExitCode)" }
} catch {
  "PS-ERROR: $($_.Exception.Message)"
}
