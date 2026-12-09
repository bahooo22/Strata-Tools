from __future__ import annotations

import datetime
import json
import pathlib

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/prefix-runtime")
MEASURED = ROOT / "summary-cancel-window-boundary-measured.json"
HARNESS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/q35_prefix_cache_gate_2026-11-26.py")


def main() -> int:
    report = json.loads(MEASURED.read_text(encoding="utf-8"))
    cancelled = report["cancelled"]
    cold = report["cold"]
    candidate = report["candidate"]
    target = int(cancelled["target"])
    processed = int(cancelled["processed"])
    ok = bool(report["metricsOk"] and cancelled["done"] and " cancel " in cancelled["done"]
              and processed >= target and processed < 30000 and cancelled["tokens"] == 0
              and cancelled["badm"] == "BADM 1 0" and candidate["resume"] == target
              and candidate["fresh"] == 30000 - target and cold["tokens"] == candidate["tokens"])
    report["ok"] = ok
    report["recheck"] = {
        "recheckedAt": datetime.datetime.now().astimezone().isoformat(),
        "measuredFrom": str(MEASURED),
        "gpuRerun": False,
        "reason": "STOP обработан на следующем 256-токенном окне; acceptance требует resume ближайшего опубликованного checkpoint, а не processed==target",
        "harness": str(HARNESS),
    }
    (ROOT / "summary-cancel.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": ok, "processed": processed, "target": target, "resume": candidate["resume"],
                      "fresh": candidate["fresh"], "gpuRerun": False}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
