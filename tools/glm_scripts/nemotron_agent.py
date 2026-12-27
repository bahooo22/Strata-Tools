"""Агентный тест канона (ctx_bench --suite agent) на Nemotron через nemotron_cb.

  python -X utf8 nemotron_agent.py --window 32k --steps 5 --out DIR [--gen 256] [--port 8290]
"""
import sys

SCRIPTS = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"
BENCH = r"C:/Projects/Strata-Tools/bench"
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, BENCH)
import nemotron_cb as ncb  # noqa: E402
import ctx_bench as cb  # noqa: E402

cb.MODELS["nemotron"] = {"engine": "nemotron"}
cb.start_server = ncb.start_server
cb.ask = ncb.ask
cb.wait_health = ncb.wait_health

if __name__ == "__main__":
    sys.argv = ["ctx_bench.py", "--model", "nemotron"] + sys.argv[1:]
    raise SystemExit(cb.main())
