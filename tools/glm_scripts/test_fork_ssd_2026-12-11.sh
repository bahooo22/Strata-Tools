#!/bin/bash
cd C:/Projects/Strata-3060Ti/engine/terminal
python -X utf8 fork_setup.py --model abiray --port 8102 --context 32768 --ssd > /tmp/fork_ssd.log 2>&1 &
PID=$!
for i in $(seq 1 150); do
  if curl -s --max-time 2 http://127.0.0.1:8102/health >/dev/null 2>&1; then echo SSD_HEALTH_OK; break; fi
  sleep 3
done
curl -s --max-time 5 http://127.0.0.1:8102/v1/models | head -c 220; echo
python -X utf8 - <<'PY'
import json,urllib.request,time
b=json.dumps({"messages":[{"role":"user","content":"Say OK"}],"max_tokens":16,"temperature":0,"thinking":False}).encode()
t=time.time()
try:
    r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8102/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=300)
    d=json.loads(r.read()); print("SSD_CHAT:",repr((d["choices"][0]["message"].get("content") or "")[:40]),round(time.time()-t,1))
except Exception as e: print("SSD_CHAT_ERR",e)
PY
kill $PID 2>/dev/null; sleep 2; echo SSD_TEST_DONE
