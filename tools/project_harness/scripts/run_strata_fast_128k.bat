@echo off
rem Страта, роль fast (KAT IQ4_XS), окно 128k, q4_0 KV, prefill 2048, MTP 0, reserve 1024.
rem Замер: pp 648.3 / tg 14.0, prompt_n 117 784 (серия +1003).
rem prefill 4096 на 128k не годится: 0 слотов экспертов («0 of 256»), pp 586.2.
rem Прежний prefill 1024 на +951 дал 248.5 / 14.4, TTFT 474 с.
call "%~dp0run_strata_chat.bat" kat-iq4xs-128k 8082
