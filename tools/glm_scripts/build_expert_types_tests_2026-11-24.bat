@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 exit /b 2
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\ninja.exe" -C "F:\tmp\expert-types-build" strata-q36 native_grouped_parity iq_multi_parity native_expert_parity nvfp4_decode_sm120_test
exit /b %ERRORLEVEL%
