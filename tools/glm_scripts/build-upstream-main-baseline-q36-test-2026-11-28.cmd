@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" --build "F:\tmp\upstream-main-baseline-build" --target prefill_fused_q36_test -j 4
