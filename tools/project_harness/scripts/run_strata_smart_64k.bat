@echo off
rem Страта, роль smart: q5-общая llmfan Q5, окно 64k, q4_0 KV, без MTP.
rem Замер: pp 140.6 / tg 18.9 при заполнении 52.9k токенов.
call "%~dp0run_strata_chat.bat" llmfan-q5-64k 8082
