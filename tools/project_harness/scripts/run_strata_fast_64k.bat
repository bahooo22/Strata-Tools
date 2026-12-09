@echo off
rem Страта, роль fast: q4-кодер KAT IQ4_XS, окно 64k, q4_0 KV, MTP 2 + draft-vocab 8192,
rem prefill 2048, att-mb 64, reserve 512 (новый рабочий профиль с 04.11).
rem Замер при заполнении 52.9k: pp 1026.8 / tg 21.7 (было 171.5/21.7 при prefill 1024).
rem Больший prefill-чанк сокращает число полных обходов слоёв; биты не меняются
rem (SHA 34ff51c7b6320bbd при prefill 1024 и 2048).
call "%~dp0run_strata_chat.bat" kat-iq4xs-64k 8082
