#!/bin/bash
cd C:/Projects/Strata-3060Ti/engine/terminal
python -X utf8 fork_setup.py --model abiray --port 8100 --context 32768 > /tmp/forktest.log 2>&1 &
PID=$!
for i in $(seq 1 90); do
  if curl -s --max-time 2 http://127.0.0.1:8100/health >/dev/null 2>&1; then echo HEALTH_OK; break; fi
  sleep 3
done
curl -s --max-time 5 http://127.0.0.1:8100/v1/models | head -c 200; echo
python -X utf8 - <<'PY'
import json,urllib.request
b=json.dumps({"messages":[{"role":"user","content":"2+2? one digit"}],"max_tokens":8,"temperature":0,"thinking":False}).encode()
try:
    r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8100/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=180)
    d=json.loads(r.read()); print("CHAT:",repr((d["choices"][0]["message"].get("content") or "")[:60]))
except Exception as e: print("CHAT_ERR",e)
PY
kill $PID 2>/dev/null; sleep 3; echo FORK_TEST_DONE
