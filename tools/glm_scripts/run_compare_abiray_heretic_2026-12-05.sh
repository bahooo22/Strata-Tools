#!/usr/bin/env bash
# Сравнение Qwen4 IQ4_XS: Abiray (imatrix) vs Heretic — general/coder, отказы, pp/tg на 32k/200k.
set -u
export PATH="/f/CUDA/cuda-13.3/bin:/c/Users/eXample/AppData/Local/Programs/nodejs:$PATH"
cd /c/Projects/Strata-3060Ti/tmp/wt-f73230dbd || exit 4
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
O="$G/2026-12-05_session/upstream-merge-71/q4cmp"
mkdir -p "$O/hard" "$O/refusal"
SERVE="$G/scripts/qwen4_serve_2026-12-05.py"
HARD="$G/scripts/qwen4_hard_2026-12-05.py"
REF="$G/scripts/qwen4_refusal_2026-12-05.py"
SPEED="$G/scripts/qwen4_speed_2026-12-05.py"
ABI_PACK="D:/Strata/packs/qwen4-abiray-iq4"
ABI_TRUNK="D:/Strata/qwen4/trunk-abiray-iq4.gguf"
ABI_PLE="D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf"
HER_PACK="D:/Strata/packs/qwen4-heretic-iq4"
HER_TRUNK="C:/qwen4/trunk-heretic-iq4.gguf"
HER_PLE="D:/Strata/models/mondk/Qwen4-35B-A3B-Heretic-IQ4_XS.gguf"

wait_health() { for _ in $(seq 1 240); do c=$(curl -s -o /dev/null -w "%{http_code}" --max-time 3 http://127.0.0.1:8187/health 2>/dev/null); [ "$c" = "200" ] && return 0; sleep 5; done; return 1; }
cleanup() { P=$(netstat -ano 2>/dev/null | grep ":8187" | grep -i LISTENING | awk '{print $5}' | head -1); [ -n "${P:-}" ] && taskkill //F //PID "$P" >/dev/null 2>&1; taskkill //F //IM strata.exe >/dev/null 2>&1; sleep 5; }

echo "=== Abiray server (ctx 32768) ==="
python "$SERVE" --pack "$ABI_PACK" --trunk "$ABI_TRUNK" --ple "$ABI_PLE" --port 8187 --ctx 32768 --tag qwen4-abiray > "$O/abiray-serve.log" 2>&1 &
SPID=$!
if wait_health; then
  python "$HARD" --port 8187 --model qwen4-abiray --profile general --out "$O/hard" --tag m71-qwen4-abiray > "$O/abiray-general.console.log" 2>&1; echo "abiray general rc=$?"
  python "$HARD" --port 8187 --model qwen4-abiray --profile coder --out "$O/hard" --tag m71-qwen4-abiray > "$O/abiray-coder.console.log" 2>&1; echo "abiray coder rc=$?"
  python "$REF" --port 8187 --tag abiray --out "$O/refusal" > "$O/abiray-refusal.log" 2>&1; echo "abiray refusal rc=$?"
else
  echo "abiray serve failed"
fi
kill "$SPID" 2>/dev/null; cleanup

echo "=== Abiray speed 32k ==="
python "$SPEED" --pack "$ABI_PACK" --trunk "$ABI_TRUNK" --ple "$ABI_PLE" --ctx 32768 --port 8187 --tag abiray-32k --out "$O" > "$O/abiray-32k.log" 2>&1; echo "abiray 32k rc=$?"
echo "=== Abiray speed 200k (kv q4_0) ==="
python "$SPEED" --pack "$ABI_PACK" --trunk "$ABI_TRUNK" --ple "$ABI_PLE" --ctx 204800 --kv q4_0 --port 8187 --tag abiray-200k --out "$O" > "$O/abiray-200k.log" 2>&1; echo "abiray 200k rc=$?"

echo "=== Heretic refusal (ctx 32768) ==="
python "$SERVE" --pack "$HER_PACK" --trunk "$HER_TRUNK" --ple "$HER_PLE" --port 8187 --ctx 32768 --tag qwen4-heretic > "$O/heretic-serve.log" 2>&1 &
HPID=$!
if wait_health; then
  python "$REF" --port 8187 --tag heretic --out "$O/refusal" > "$O/heretic-refusal.log" 2>&1; echo "heretic refusal rc=$?"
else
  echo "heretic serve failed"
fi
kill "$HPID" 2>/dev/null; cleanup
echo "ALL DONE"
