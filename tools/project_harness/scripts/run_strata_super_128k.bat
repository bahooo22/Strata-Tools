@echo off
rem Страта, KAT IQ4_XS, окно 128k + super-chunk N=4 (MTP 0, reserve 1024).
rem N=1 671.6 → N=4 813.4 pp (+21 %), tg 15.5 → 15.7, TTFT 166.5 → 137.5 с;
rem слотов 7 → 5. Без STRATA_Q36_SUPER_CHUNK (или =1) — старый путь бит-в-бит.
set "STRATA_Q36_SUPER_CHUNK=4"
call "%~dp0run_strata_chat.bat" kat-iq4xs-128k-super 8082
