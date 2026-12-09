@echo off
rem Страта, роль smart: llmfan Q5, окно 80k, q4_0 KV, без MTP.
rem Замер 64k: pp 140.6 / tg 18.9. 80k снимается в этой серии.
call "%~dp0run_strata_chat.bat" llmfan-q5-80k 8082
