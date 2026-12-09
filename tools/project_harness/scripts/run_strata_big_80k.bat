@echo off
rem Страта, роль big — объёмная по окну. На 80k все модели имеют одно окно,
rem поэтому big совпадает со smart (llmfan Q5); отдельной модели нет.
call "%~dp0run_strata_smart_80k.bat" %*
