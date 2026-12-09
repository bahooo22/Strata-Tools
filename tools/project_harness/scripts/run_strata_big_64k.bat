@echo off
rem Страта, роль big: объёмная по окну. На 64k совпадает со smart (llmfan Q5);
rem отдельная роль big появится на 80k.
call "%~dp0run_strata_chat.bat" llmfan-q5-64k 8082
