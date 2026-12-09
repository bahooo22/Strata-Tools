@echo off
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b %errorlevel%
"C:\Projects\Strata-3060Ti\engine\terminal\.venv\Scripts\cmake.exe" --build "F:\tmp\q35-route-selector-integration-build" --target q36_prompt_route_test -j 4
exit /b %errorlevel%
