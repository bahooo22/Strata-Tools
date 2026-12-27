#!/bin/bash
# Проверка EOS-остановки после смены токенизатора на пакетный (im_end = 248046 одним токеном).
set -u
cd C:/Projects/Strata-3060Ti/engine/terminal || exit 1
.venv/Scripts/python.exe fork_setup.py --model abiray --port 8107 --context 32768 > /tmp/fork_eosfix.log 2>&1 &
PID=$!
for i in $(seq 1 150); do curl -s --max-time 2 http://127.0.0.1:8107/health >/dev/null 2>&1 && break; sleep 3; done
python -X utf8 - <<'PY'
import json,urllib.request,time
for body in ({"messages":[{"role":"user","content":"привет"}],"max_tokens":128,"temperature":0},
             {"messages":[{"role":"user","content":"привет"}],"max_tokens":128,"temperature":0,"thinking":False}):
    b=json.dumps(body).encode(); t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8107/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=240)
        d=json.loads(r.read()); c=d["choices"][0]; m=c["message"]
        print("content",repr((m.get("content") or "")[:90]))
        print("reason",c.get("finish_reason"),"n",d.get("usage",{}).get("completion_tokens"),round(time.time()-t,1))
    except Exception as e: print("ERR",type(e).__name__,e,round(time.time()-t,1))
PY
kill $PID 2>/dev/null; sleep 2; echo EOS_FIX_TEST_DONE
