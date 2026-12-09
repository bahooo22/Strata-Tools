@echo off
rem start_qwen4_fork_2026-12-06.bat - запуск форка со всеми принятыми улучшениями (рекомендованный агентный профиль).
rem Профиль по замерам: prefill 4096 (fused-порог апстрима), reserve 512 (+слоты), conversation cache 4096 +
rem prompt-cache 512/tail (полный reuse префикса: агентный сценарий 61,7 с против 95,6), spec 2 без DF2
rem (в агентном режиме драфтер проигрывает: 74,2 с), KV q4_0 на окне > 64k.
rem Порт 8080, OpenAI API на http://127.0.0.1:8080/v1 ; лог E:\tmp\qwen4-fork-serve.log
setlocal
set ROOT=C:\Projects\Strata-3060Ti\engine
set EXE=G:\tmp\build-q4lite-merge028\strata.exe
set PACK=D:\Strata\packs\qwen4-abiray-iq4
set TRUNK=D:\Strata\qwen4\trunk-abiray-iq4.gguf
set PLE=D:\Strata\models\Abiray\Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf
set PROFILE=C:\Projects\Strata-3060Ti\tmp\qwen4-profile.bin
set LOG=E:\tmp\qwen4-fork-serve.log
set CFG=%TEMP%\qwen4-fork-cfg.json
set CUDA=F:\CUDA\cuda-13.3\bin
> "%CFG%" echo {
>> "%CFG%" echo  "exe": "%EXE%",
>> "%CFG%" echo  "cwd": "G:\tmp\build-q4lite-merge028",
>> "%CFG%" echo  "args": ["--pack","%PACK%","--native","%TRUNK%","--native-dense-gguf","%TRUNK%","--ple-gguf","%PLE%","--expert-profile","%PROFILE%","--expert-cache","auto","--spec","2","--prefill","8192","--ple-io","direct","--max-context","204800","--kv","q4_0","--vram-reserve-mib","512","--conversation-cache-mib","4096","--prompt-cache-every","512","--prompt-cache-tail"],
>> "%CFG%" echo  "tokenizer": "C:\Projects\Strata-3060Ti\tmp\qt4-tokenizer",
>> "%CFG%" echo  "model_name": "qwen4-abiray-fork",
>> "%CFG%" echo  "arch": "qwen4exp_q4_lite",
>> "%CFG%" echo  "lib_dirs": ["G:\tmp\build-q4lite-merge028","%CUDA%"],
>> "%CFG%" echo  "log": "%LOG%",
>> "%CFG%" echo  "port": 8080,
>> "%CFG%" echo  "lazy_load": false,
>> "%CFG%" echo  "min_free_vram_mib": 0,
>> "%CFG%" echo  "env": {"PATH": "%CUDA%;%PATH%"}
>> "%CFG%" echo }
set PATH=%CUDA%;%PATH%
cd /d "%ROOT%\terminal"
python -m serve.server --engine strata --config "%CFG%" --port 8080
