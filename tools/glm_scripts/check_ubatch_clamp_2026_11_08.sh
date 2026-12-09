#!/bin/bash
# Ищем, где llama.cpp ограничивает ubatch значением batch — проверяем утверждение в bats.
LM="C:/Projects/Strata-3060Ti/llama-master"
echo "== grep n_ubatch / n_batch в common и src =="
grep -rn "n_ubatch" "$LM/common/arg.cpp" 2>/dev/null | head -12
echo "---"
grep -rn "ubatch" "$LM/common/common.cpp" 2>/dev/null | head -12
echo "---"
grep -rn "n_ubatch = std::min\|n_ubatch > \|std::min(sparams.n_batch" "$LM/common" "$LM/src" 2>/dev/null | head -12
echo
echo "== где инициализируется ubatch в llama_batch / llama.cpp =="
grep -rn "n_ubatch" "$LM/src/llama.cpp" 2>/dev/null | head -10
