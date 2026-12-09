@echo off
rem Страта, KAT IQ4_XS, окно 256k + super-chunk N=4 (MTP 0, reserve 512, att 256).
rem Промпт без MMQ: staging (819 МиБ) не выделяется и уходит в слоты — иначе 256k не влезает
rem (не хватает ~140-180 МиБ даже до нуля слотов). Ожидание: слотов ~9-10.
rem Расчёт и альтернативы (att64+MMQ и др.): glm/2026-11-05_session/prep2/context-160k-256k.md.
rem ЭКСПЕРИМЕНТАЛЬНЫЙ: в роли не включать до needle-контроля; окно ещё не проверено.
set "STRATA_Q36_SUPER_CHUNK=4"
set "STRATA_Q36_NO_MMQ=1"
call "%~dp0run_strata_chat.bat" kat-iq4xs-256k 8091
