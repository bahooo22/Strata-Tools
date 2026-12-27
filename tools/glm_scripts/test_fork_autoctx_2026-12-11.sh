#!/bin/bash
cd C:/Projects/Strata-3060Ti/engine/terminal
python -X utf8 fork_setup.py --model abiray --port 8101 --context 0 > /tmp/forkauto.log 2>&1 &
PID=$!
for i in $(seq 1 120); do
  if curl -s --max-time 2 http://127.0.0.1:8101/health >/dev/null 2>&1; then echo HEALTH_OK; break; fi
  sleep 3
done
curl -s --max-time 5 http://127.0.0.1:8101/v1/models | head -c 400; echo
kill $PID 2>/dev/null; sleep 2; echo AUTOCTX_TEST_DONE
