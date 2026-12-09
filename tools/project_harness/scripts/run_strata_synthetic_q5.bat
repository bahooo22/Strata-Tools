@echo off
rem Синтетическая qwen35moe q5_1 (матрицы Q5_1, эксперты Q8_0): 4 слоя, 256 экспертов, окно 16k.
call "%~dp0run_strata_chat.bat" synthetic-q5 8084
