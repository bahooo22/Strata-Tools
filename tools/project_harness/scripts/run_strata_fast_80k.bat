@echo off
rem Страта, роль fast (KAT IQ4_XS), окно 80k, q4_0 KV, MTP 2 + draft-vocab 8192,
rem prefill 2048, att-mb 64, reserve 512.
rem Замер при заполнении 78.3k: pp 1044 / tg 22.7 (было 160.8/18.1 при prefill 1024).
call "%~dp0run_strata_chat.bat" kat-iq4xs-80k 8082
