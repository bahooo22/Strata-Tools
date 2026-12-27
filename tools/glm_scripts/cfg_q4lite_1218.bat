@echo off
rem Гейт конфигурации q4lite (только configure, без сборки): проверяет, что список
rem источников q4_mixer_sources.cmake и q4lite/CMakeLists.txt разрешается в существующие
rem файлы. Используется как гейт переездов/фиксов путей (сеанс 18.12).
rem Ожидаемые коды: CFG_RC=0 - конфигурация прошла; CFG_RC!=0 - см. лог (Cannot find source file).
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
set PATH=F:\CUDA\cuda-13.3\bin\x64;%PATH%
cmake -G Ninja -S C:\Projects\Strata-3060Ti\tmp\wt-nemotron-1217\engine\src\q4lite -B F:\tmp\q4lite-cfg-1218 -DQ4LITE_CUDA_ARCH=86
echo CFG_RC=%ERRORLEVEL%
exit /b %ERRORLEVEL%