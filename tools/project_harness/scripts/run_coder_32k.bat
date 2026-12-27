@echo off
rem Qwen3-Coder-30B-A3B (48 MoE layers): 12 expert layers on the GPU (--n-cpu-moe 36),
rem dense + KV on the GPU, KV q8. 32k context.
rem ВНИМАНИЕ: модели coder30b нет на диске (D:\Strata\models\coder30b отсутствует);
rem скрипт оставлен на случай возврата модели.
set "PATH=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin\x64;C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.3\bin;%PATH%"
"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-master\build-master\bin\llama-server.exe" ^
  -m "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" ^
  -ngl 99 ^
  --load-mode none ^
  --n-cpu-moe 36 ^
  -c 32768 ^
  -np 1 ^
  -fa on ^
  -ctk q8_0 -ctv q8_0 ^
  -ub 512 -b 2048 ^
  -t 6 -tb 8 ^
  --context-shift ^
  --tools all ^
  --host 127.0.0.1 --port 8081
