@echo off
rem Страта, роль coder: q5-кодер KAT Q5 (ssm Q8_0), окно 64k, q4_0 KV, без MTP.
rem Замер: pp 140.7 / tg 18.6 при заполнении 52.9k токенов.
call "%~dp0run_strata_chat.bat" kat-q5-64k 8082
