@echo off
setlocal
set PATH=C:\Users\eXample\AppData\Local\Programs\Python\Python312;C:\Program Files\Git\bin;C:\Program Files\Git\usr\bin;C:\Windows\System32;C:\Windows
set QLOG=E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-24_session\w23-quality\results-nemotron\queue.log
:again
"C:\Program Files\Git\bin\bash.exe" -c "bash /e/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/run_w23_nemotron.sh 8198" >> F:\tmp\nemo_auto.out 2>&1
findstr /C:"nemotron queue drained" "%QLOG%" >NUL 2>&1
if errorlevel 1 (
  timeout /t 30 /nobreak >NUL
  goto again
)
exit /b 0
