#!/bin/bash
# Шаг E, сборка с гейтом по числу CTA: A/B рук cta / always / bn64 на 4k, 32k и cta / bn64 на 200k.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/stepE"
cd "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts" || exit 1

: > "$S/ab-cta.progress"
python -X utf8 nem_stepE_iq4nl_1218.py ab 8192 prompt4096.txt 3 \
  "cta@X=0" "always@STRATA_DENSE_IQ4NL_BN128=1" "bn64@STRATA_DENSE_IQ4NL_BN128=0" \
  >> "$S/ab-cta.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB4K-CTA.txt"
echo "[32k]" >> "$S/ab-cta.progress"
python -X utf8 nem_stepE_iq4nl_1218.py ab 40960 prompt32768.txt 2 \
  "cta@X=0" "always@STRATA_DENSE_IQ4NL_BN128=1" "bn64@STRATA_DENSE_IQ4NL_BN128=0" \
  >> "$S/ab-cta.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB32K-CTA.txt"
echo "[200k]" >> "$S/ab-cta.progress"
python -X utf8 nem_stepE_iq4nl_1218.py ab 245760 prompt204800.txt 2 \
  "cta@X=0" "bn64@STRATA_DENSE_IQ4NL_BN128=0" \
  >> "$S/ab-cta.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB200K-CTA.txt"
echo "AB-CTA-DONE" >> "$S/ab-cta.progress"
