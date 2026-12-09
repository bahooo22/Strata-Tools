#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
TASK_ID = "MMQ-DEVICE-METADATA"
TASK = REPO / "docs/workflow/tasks" / TASK_ID
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/mmq-device-metadata/threshold-closure.json")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    state_path = REPO / "docs/workflow/state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    task = state["tasks"][TASK_ID]
    task["gate"] = "CLEANUP"
    task["integration"] = {"verdict": "ARCHIVED", "at": now, "reason": "Ожидаемый эффект +1–3% pp ниже пользовательского порога 5%."}
    task["threshold"] = {"minimumEndToEndPct": 5, "expectedUpperPct": 3, "decision": "excluded"}
    task["review"] = {"verdict": "not-required", "reason": "Эксперимент исключён до code/review/build/GPU."}
    task["artifacts"]["DECISION_RECORD"] = {"path": f"docs/workflow/tasks/{TASK_ID}/DECISION_RECORD.md", "author": "A", "sha256": sha(TASK / "DECISION_RECORD.md"), "status": "ARCHIVED", "recordedAt": now}
    task["updatedAt"] = now
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    events_path = REPO / "docs/workflow/events.jsonl"
    events = [
        {"time": now, "taskId": TASK_ID, "event": "artifact", "actor": "A", "name": "DECISION_RECORD", "path": f"docs/workflow/tasks/{TASK_ID}/DECISION_RECORD.md", "status": "ARCHIVED"},
        {"time": now, "taskId": TASK_ID, "event": "threshold-exclusion", "actor": "443fddf1-c6a1-4de1-a762-0b61e5ca941c", "minimumEndToEndPct": 5, "expectedUpperPct": 3, "decision": "excluded"},
        {"time": now, "taskId": TASK_ID, "event": "transition", "actor": "443fddf1-c6a1-4de1-a762-0b61e5ca941c", "from": "G1", "to": "CLEANUP", "note": "Порог 5% исключил гипотезу до реализации; generic optimization transition не применяется."},
    ]
    with events_path.open("a", encoding="utf-8") as fh:
        for event in events:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    report = {"ok": True, "taskId": TASK_ID, "gate": task["gate"], "integration": task["integration"]["verdict"], "threshold": task["threshold"], "events": len(events), "at": now}
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
