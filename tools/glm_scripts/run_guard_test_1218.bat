@echo off
rem Прогон engine/bench/test_gfx906_qsa_query_swizzle_guard.py под MSVC (CXX=cl):
rem на машине нет компилятора gcc-семейства; тест использует -флаги, которые cl
rem игнорирует с D9002, а -I и имена файлов понимает.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
cd /d C:\Projects\Strata-3060Ti\tmp\wt-nemotron-1217
set CXX=cl
"C:\Users\eXample\AppData\Local\Programs\Python\Python312\python.exe" engine\bench\test_gfx906_qsa_query_swizzle_guard.py
echo GUARD_RC=%ERRORLEVEL%