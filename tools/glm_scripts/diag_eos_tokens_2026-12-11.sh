#!/bin/bash
# Диагностика незавершения по EOS: дамп выданных токенов движка (STRATA_DUMP_TOKENS_DIR) на 32k.
set -u
DUMP="C:/Projects/Strata-3060Ti/tmp/eos-dump"
rm -rf "$DUMP"; mkdir -p "$DUMP"
cd C:/Projects/Strata-3060Ti/engine/terminal || exit 1
STRATA_DUMP_TOKENS_DIR="$DUMP" .venv/Scripts/python.exe fork_setup.py --model abiray --port 8106 --context 32768 > /tmp/fork_eos.log 2>&1 &
PID=$!
for i in $(seq 1 150); do curl -s --max-time 2 http://127.0.0.1:8106/health >/dev/null 2>&1 && break; sleep 3; done
python -X utf8 - <<'PY'
import json,urllib.request,time
b=json.dumps({"messages":[{"role":"user","content":"привет"}],"max_tokens":128,"temperature":0,"thinking":False}).encode()
t=time.time()
try:
    r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8106/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=300)
    d=json.loads(r.read()); m=d["choices"][0]["message"]
    print("content",repr((m.get("content") or "")[:80]))
    print("reason",d["choices"][0].get("finish_reason"),round(time.time()-t,1),d.get("usage"))
except Exception as e: print("ERR",type(e).__name__,e,round(time.time()-t,1))
PY
kill $PID 2>/dev/null; sleep 2
echo DUMP_FILES
for f in "$DUMP"/*.txt; do echo "== $f"; cat "$f"; echo; done
tail -5 /tmp/fork_eos.log
echo EOS_DIAG_DONE
