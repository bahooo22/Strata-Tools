#!/bin/bash
# finish_2026-12-10: тесты 7db -> приёмка -> отчёты -> гейт -> ff/push -> KAT MMLU/HE+ -> Q10 A/B
set -u
G="E:/eXample/Documents/Source/Github/_work_with_llm/glm"
S="C:/Projects/Strata-3060Ti/engine/docs/tools/ctx_bench.py"
ACC="$G/2026-12-10_session/accept-7db"
C7="G:/tmp/build-sync7db"; B3="G:/tmp/build-sync3c"
mkdir -p "$ACC"
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
log(){ echo "[$(date +%H:%M:%S)] $*"; }

# A) тесты: ждать все 4 exe (или RC= в логе)
for i in $(seq 1 80); do
  n=$(ls G:/tmp/build-sync7db-tests/{gemm_w16_parity,iq_multi_parity,native_expert_down_ref_test,native_grouped_parity}.exe 2>/dev/null | wc -l)
  [ "$n" = 4 ] && break
  grep -q '^RC=' "$G/2026-12-10_session/tests-7db.log" && break
  sleep 30
done
cd G:/tmp/build-sync7db-tests || { log "NO_TESTS_DIR"; exit 1; }
for e in iq_multi_parity native_expert_down_ref_test gemm_w16_parity native_grouped_parity; do
  timeout 1800 ./$e.exe > "$ACC/test-$e.log" 2>&1; log "$e rc=$? $(tail -n 1 "$ACC/test-$e.log" | cut -c1-90)";
done

# B) smoke
python -X utf8 "$G/scripts/accept_7db.py" --out "$ACC" --smoke 2>&1 | tail -2

# C) speed
bash "$G/scripts/run_accept7db_2026-12-10.sh" > "$G/2026-12-10_session/accept-7db.log" 2>&1

# D) KAT MMLU с новым парсером + HE+ пустая code
python -X utf8 "C:/Projects/Strata-3060Ti/engine/docs/tools/general_bench.py" --model kat --suite mmlu --limit 30 \
  --exe "$C7/strata-q36.exe" --out "$G/2026-12-09_session/grid2/general" 2>&1 | tail -1
python - <<'PY'
import json,pathlib
p=pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-08_session/grid/heplus/kat-heplus.jsonl")
rows=[json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
keep=[r for r in rows if (r.get("code") or "").strip()]
p.write_text("\n".join(json.dumps(r,ensure_ascii=False) for r in keep)+"\n",encoding="utf-8")
print("HE+ kat keep",len(keep),"drop",len(rows)-len(keep))
PY
python -X utf8 "$G/scripts/heplus_runner.py" --model kat --exe "$C7/strata-q36.exe" --out "$G/2026-12-08_session/grid/heplus" 2>&1 | tail -1

# E) (Q10 отложен: env ещё не запрограммирован — замер не имеет смысла)
echo FINISH_ACCEPT_DONE
