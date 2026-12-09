@echo off
rem Страта, KAT IQ4_XS, окно 96k + super-chunk N=4 (слой-мажорный обход, MTP 0).
rem N=1 800.9 → N=4 1024.0 pp (+28 %), tg 16.7 → 17.2, TTFT 108.1 → 84.6 с.
rem Без STRATA_Q36_SUPER_CHUNK (или =1) работает старый путь бит-в-бит.
set "STRATA_Q36_SUPER_CHUNK=4"
call "%~dp0run_strata_chat.bat" kat-iq4xs-96k-super 8082
