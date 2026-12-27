#!/bin/bash
# e2e: START-HERE (fork_setup) с images on -> POST /v1/images/generations (strata runner) -> чат «привет».
set -u
export PATH="/f/CUDA/cuda-13.3/bin:$PATH"
E="C:/Projects/Strata-3060Ti/engine"
OUT="E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session/evidence"
mkdir -p "$OUT"
cd "$E/terminal" || exit 1
.venv/Scripts/python.exe fork_setup.py --model abiray --port 8113 --context 32768 --images on --images-profile viggle4 > "$OUT/fork_viggle2.log" 2>&1 &
PID=$!
for i in $(seq 1 120); do curl -s --max-time 2 http://127.0.0.1:8110/health >/dev/null 2>&1 && break; sleep 3; done
curl -s http://127.0.0.1:8110/health | python -X utf8 -c "import json,sys; d=json.load(sys.stdin); print('health images:', d.get('image_generation'))"
python -X utf8 - <<'PY'
import json,time,urllib.request
def post(path, body, timeout):
    b=json.dumps(body).encode(); t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8110"+path,data=b,headers={"Content-Type":"application/json"}),timeout=timeout)
        return json.loads(r.read()), round(time.time()-t,1), None
    except Exception as e:
        return None, round(time.time()-t,1), f"{type(e).__name__}: {e}"
d,dt,err=post("/v1/images/generations", {"prompt":"a cartoon sloth mascot waving, flat vector illustration","size":"512x512","seed":42,"response_format":"url"}, 1800)
print("image", "ERR "+err if err else f"{dt}s url={d['data'][0].get('url')} strata={d.get('strata')}")
d,dt,err=post("/v1/chat/completions", {"messages":[{"role":"user","content":"привет"}],"max_tokens":64,"temperature":0}, 300)
print("chat", "ERR "+err if err else f"{dt}s finish={d['choices'][0].get('finish_reason')} content={d['choices'][0]['message'].get('content','')[:40]!r}")
PY
kill $PID 2>/dev/null; sleep 2
tail -20 "$OUT/fork_images.log" 2>/dev/null; echo IMAGES_E2E_DONE
