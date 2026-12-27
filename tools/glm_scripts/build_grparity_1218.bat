@echo off
rem Сборка parity-бинарей gr-фичи для сеанса 18.12: тот же vcvars64, что и в build_nemotron_1218.bat.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
ninja gr_parity fused_gr_bench
exit /b %ERRORLEVEL%