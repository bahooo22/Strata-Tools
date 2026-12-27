@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat" >nul
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" --build "G:\tmp\build-qwen4-reconcile-tests" --target gemm_w16_parity iq_multi_parity native_expert_down_ref_test native_grouped_parity -- -j 6
exit /b %ERRORLEVEL%
