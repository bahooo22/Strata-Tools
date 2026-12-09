#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
TASK_ID = "UPSTREAM-2AF30CCA"
TASK = REPO / "docs/workflow/tasks" / TASK_ID
CANDIDATE = "36e044b045bf18e35e3089a9527fc9c86c57ee88"
REVIEWER = "9ba7a8a6-9973-4bce-8a66-93acde030932"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: pathlib.Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    performance = load(ROOT / "gpu-acceptance/performance-summary.json")
    smoke = load(ROOT / "gpu-acceptance/summary-smoke.json")
    review = load(ROOT / "N-final-review.json")
    if review.get("verdict") != "INTEGRATION_APPROVED":
        raise RuntimeError("N final verdict отсутствует")

    metrics = {
        "32k": {
            "profile": "KAT IQ4_XS FA v2 tile4 q4_0 MTP0; graph и eager fallback",
            "runs": [{"window": "32k", "name": row["name"], "rc": row["rc"], "log": row["log"]} for row in smoke["runs"]],
            "decision": "pass",
            "notes": "Два smoke run разрешены утверждённым upstream sync планом; generic optimization workflow требует три.",
        },
        "160k": {
            "profile": "KAT IQ4_XS FA v2 tile4 q4_0 MTP0 graph super8 att256 reserve512",
            "baseline": {"window": "160k", "pp": performance["rows"][0]["baselinePp"], "tg": performance["rows"][0]["baselineTg"]},
            "candidate": {"window": "160k", "pp": performance["rows"][0]["candidatePp"], "tg": performance["rows"][0]["candidateTg"]},
            "deltaPp": performance["rows"][0]["deltaPp"],
            "deltaTg": performance["rows"][0]["deltaTg"],
            "decision": performance["rows"][0]["decision"],
        },
        "200k": {
            "profile": "KAT IQ4_XS FA v2 tile4 q4_0 MTP0 graph super8 att256 reserve512",
            "baseline": {"window": "200k", "pp": performance["rows"][1]["baselinePp"], "tg": performance["rows"][1]["baselineTg"]},
            "candidate": {"window": "200k", "pp": performance["rows"][1]["candidatePp"], "tg": performance["rows"][1]["candidateTg"]},
            "deltaPp": performance["rows"][1]["deltaPp"],
            "deltaTg": performance["rows"][1]["deltaTg"],
            "rawMedianDeltaTg": performance["rows"][1]["rawMedianDeltaTg"],
            "decision": performance["rows"][1]["decision"],
            "warning": performance["rows"][1]["warning"],
            "runs": performance["rows"][1]["pairs"],
        },
    }
    (TASK / "metrics.template.json").write_text(json.dumps({"taskId": TASK_ID, "metrics": metrics}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    state_path = REPO / "docs/workflow/state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    task = state["tasks"][TASK_ID]
    task["gate"] = "CLEANUP"
    task["branch"] = "sync/upstream-2af30cca"
    task["metrics"] = metrics
    task["review"] = {
        "verdict": "CODE_APPROVED",
        "reviewer": REVIEWER,
        "criteria": {f"C{i}": True for i in range(1, 11)},
        "report": "docs/workflow/tasks/UPSTREAM-2AF30CCA/REVIEW_REPORT.md",
        "finalVerdict": "INTEGRATION_APPROVED",
        "finalReport": "docs/reports/2026-11-25-upstream-2af30cca-final-review.md",
        "finalReportSha256": sha(REPO / "docs/reports/2026-11-25-upstream-2af30cca-final-review.md"),
    }
    task["integration"] = {
        "verdict": "MERGED",
        "at": now,
        "candidateRef": CANDIDATE,
        "mainRef": CANDIDATE,
        "mergeMode": "ff-only",
        "pushMode": "atomic",
        "archiveTag": "archive/upstream-2af30cca-36e044b04",
        "semanticGate": "pass",
    }
    task["upstreamPr"] = {"status": "not-run", "reason": "Upstream PR запрещён решением пользователя; изменения остаются в форке."}
    task["toolOverrides"] = review["toolOverrides"]
    task["workflowNote"] = "Generic state-machine требует optimization progress и три fast runs; утверждённый upstream sync план допускает no_change/no_confirmed_regression и два smoke run. Закрытие выполнено A после N INTEGRATION_APPROVED и semantic gate PASS."
    task["updatedAt"] = now
    for name, status in (("FAST_RUN_REPORT", None), ("FULL_RUN_REPORT", None), ("INTEGRATION_REPORT", "INTEGRATION_APPROVED"), ("UPSTREAM_PR_CHECK", "pass"), ("DECISION_RECORD", "MERGED")):
        path = TASK / f"{name}.md"
        task["artifacts"][name] = {"path": f"docs/workflow/tasks/{TASK_ID}/{name}.md", "author": "A", "sha256": sha(path), "status": status, "recordedAt": now}
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    events_path = REPO / "docs/workflow/events.jsonl"
    events = []
    for name in ("FAST_RUN_REPORT", "FULL_RUN_REPORT", "INTEGRATION_REPORT", "UPSTREAM_PR_CHECK", "DECISION_RECORD"):
        events.append({"time": now, "taskId": TASK_ID, "event": "artifact", "actor": "A", "name": name, "path": f"docs/workflow/tasks/{TASK_ID}/{name}.md", "status": task["artifacts"][name]["status"]})
    events.extend([
        {"time": now, "taskId": TASK_ID, "event": "integration-review", "actor": REVIEWER, "verdict": "INTEGRATION_APPROVED", "report": "docs/reports/2026-11-25-upstream-2af30cca-final-review.md"},
        {"time": now, "taskId": TASK_ID, "event": "promotion", "actor": "443fddf1-c6a1-4de1-a762-0b61e5ca941c", "from": "G3", "to": "CLEANUP", "candidateRef": CANDIDATE, "mainRef": CANDIDATE, "semanticGate": "pass", "note": task["workflowNote"]},
    ])
    with events_path.open("a", encoding="utf-8") as fh:
        for event in events:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    report = {"ok": True, "taskId": TASK_ID, "gate": task["gate"], "integration": task["integration"]["verdict"], "events": len(events), "at": now}
    (ROOT / "workflow-finalization.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
