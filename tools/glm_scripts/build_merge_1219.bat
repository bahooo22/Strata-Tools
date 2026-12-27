@echo off
rem Сборка strata.exe мерж-кандидата (сеанс 19.12): vcvars64 обязательна, иначе nvcc не видит cl.exe.
rem Лог пишется в F:\tmp\build-merge-1218\build.log; маркер готовности: NINJA_RC=.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
cd /d F:\tmp\build-merge-1218
ninja strata > build.log 2>&1
echo NINJA_RC=%ERRORLEVEL% >> build.log
exit /b %ERRORLEVEL%