@echo off
rem Страта, KAT IQ4_XS, окно 160k + super-chunk N=4 (MTP 0, reserve 512, att 256).
rem Ожидание: слотов ~9-10 (128k при att256/res512 даёт 15); pp/tg — оценка 500-600 / 11-12.
rem Расчёт и пороги: glm/2026-11-05_session/prep2/context-160k-256k.md.
rem ЭКСПЕРИМЕНТАЛЬНЫЙ: в роли не включать до needle-контроля.
rem 160k: S=9 и ctx 163840 подтверждены smoke; needle mid/end 1/4 (mid 1/2, end 0/2);
rem идут контроль 128k (N=4) и 160k SUPER=1 — отделяют длину окна от super.
set "STRATA_Q36_SUPER_CHUNK=4"
call "%~dp0run_strata_chat.bat" kat-iq4xs-160k 8090
