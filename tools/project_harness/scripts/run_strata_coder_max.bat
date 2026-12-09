@echo off
chcp 65001 >nul
rem Coder max window 224k (229376): att 256, super 8, reserve 512. Built by coder grid 11.11.
set STRATA_Q36_FA_LAYER=all
set STRATA_Q36_SUPER_CHUNK=8
"C:\Projects\Strata-3060Ti\engine-kit-kitall\build-kit\strata-q36.exe" --native "D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf" --max-context 229376 --chunk 128 --batch 1 --no-graph --prefill 2048 --mtp 0 --draft-vocab 8192 --kv-type q4_0 --vram-reserve-mib 512 --att-mb 256
