@echo off
rem Страта, роль fast (KAT IQ4_XS), окно 96k, q4_0 KV, MTP 2 + draft-vocab 8192,
rem prefill 2048, att-mb 64, reserve 512 (рабочий профиль с 04.11).
rem Замер при заполнении 93k: pp 1053 / tg 24.0 (было 573.8/21.4 при prefill 1024);
rem prefill 4096 дал pp 1608 / tg 17.3-19.7 — быстрее, но слотов экспертов остаётся 3.
call "%~dp0run_strata_chat.bat" kat-iq4xs-96k 8082
