@echo off
rem Синтетическая qwen35moe q4_0 для быстрых тестов движка: 4 слоя, 256 экспертов, окно 16k.
call "%~dp0run_strata_chat.bat" synthetic-q4 8084
