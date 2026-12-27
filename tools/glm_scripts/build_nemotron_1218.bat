@echo off
rem Сборка strata.exe для сеанса 18.12: vcvars64 обязательна, иначе nvcc не видит cl.exe.
rem build_band_1218.bat использовал >/dev/null — под cmd это битый путь, редирект роняет всю строку и vcvars не применяется.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d F:\tmp\build-nemotron-1217
ninja strata
exit /b %ERRORLEVEL%
