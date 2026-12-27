#!/bin/bash
cd C:/Projects/Strata-3060Ti/engine/terminal
.venv/Scripts/python.exe fork_setup.py --model abiray --port 8103 --context 0 > /tmp/forkdeps.log 2>&1 &
PID=$!
for i in $(seq 1 180); do
  if curl -s --max-time 2 http://127.0.0.1:8103/health >/dev/null 2>&1; then echo DEPS_HEALTH_OK; break; fi
  sleep 3
done
curl -s --max-time 5 http://127.0.0.1:8103/v1/models | head -c 180; echo
kill $PID 2>/dev/null; sleep 2; echo DEPS_TEST_DONE
