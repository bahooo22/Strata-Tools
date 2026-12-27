#!/bin/bash
# G4 fast 32k: три запроса на 32k (LLM не задет правками image).
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
cd C:/Projects/Strata-3060Ti/engine/terminal || exit 1
.venv/Scripts/python.exe fork_setup.py --model abiray --port 8111 --context 32768 --images off > "$OUT/fast32k.log" 2>&1 &
PID=$!
for i in $(seq 1 150); do curl -s --max-time 2 http://127.0.0.1:8111/health >/dev/null 2>&1 && break; sleep 3; done
python -X utf8 - <<'PY'
import json,time,urllib.request
runs=[]
for k in (1,2,3):
    b=json.dumps({"messages":[{"role":"user","content":"привет"}],"max_tokens":64,"temperature":0}).encode(); t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8111/v1/chat/completions",data=b,headers={"Content-Type":"application/json"}),timeout=300)
        d=json.loads(r.read()); c=d["choices"][0]
        runs.append({"run":k,"window":"32k","seconds":round(time.time()-t,2),"finish":c.get("finish_reason"),"tokens":d["usage"]["completion_tokens"]})
    except Exception as e:
        runs.append({"run":k,"window":"32k","error":f"{type(e).__name__}: {e}"})
print(json.dumps(runs, ensure_ascii=False))
PY
kill $PID 2>/dev/null; sleep 2; echo FAST32K_DONE
