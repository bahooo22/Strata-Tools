#!/bin/bash
# Шаг E, финальная сборка с порогом T>=640: A/B трёх рук (gated / bn64 / always) на 4k, 32k, 200k.
set -u
S="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-18_session/perf-audit-1218/stepE"
cd "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts" || exit 1
ARMS='"gated@X=0" "bn64@STRATA_DENSE_IQ4NL_BN128=0" "always@STRATA_DENSE_IQ4NL_BN128=1"'

echo "[4k]" > "$S/ab-gated.progress"
eval python -X utf8 nem_stepE_iq4nl_1218.py ab 8192 prompt4096.txt 3 $ARMS >> "$S/ab-gated.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB4K-GATED.txt"
echo "[32k]" >> "$S/ab-gated.progress"
eval python -X utf8 nem_stepE_iq4nl_1218.py ab 40960 prompt32768.txt 2 $ARMS >> "$S/ab-gated.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB32K-GATED.txt"
echo "[200k]" >> "$S/ab-gated.progress"
eval python -X utf8 nem_stepE_iq4nl_1218.py ab 245760 prompt204800.txt 2 $ARMS >> "$S/ab-gated.progress" 2>&1
cp "$S/IQ4NL-AB-SUMMARY.txt" "$S/AB200K-GATED.txt"
echo "AB-GATED-DONE" >> "$S/ab-gated.progress"
