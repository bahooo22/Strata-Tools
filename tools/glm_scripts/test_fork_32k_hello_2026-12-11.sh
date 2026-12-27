#!/bin/bash
cd C:/Projects/Strata-3060Ti/engine/terminal
.venv/Scripts/python.exe fork_setup.py --model abiray --port 8104 --context 32768 > /tmp/fork32.log 2>&1 &
PID=$!
for i in $(seq 1 150); do curl -s --max-time 2 http://127.0.0.1:8104/health >/dev/null 2>&1 && break; sleep 3; done
python -X utf8 - <<'PY'
import json,urllib.request,time
for mt in (16,64):
    b=json.dumps({"messages":[{"role":"user","content":"привет"}],"max_tokens":mt,"temperature":0,"thinking":False}).encode()
    t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8104/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=180)
        d=json.loads(r.read()); m=d["choices"][0]["message"]; print("mt",mt,"content",repr((m.get("content") or "")[:50]),"reason",repr((m.get("reasoning_content") or "")[:30]),round(time.time()-t,1),d.get("usage"))
    except Exception as e: print("mt",mt,"ERR",type(e).__name__,round(time.time()-t,1))
PY
kill $PID 2>/dev/null; sleep 2; echo HELLO_TEST_DONE
