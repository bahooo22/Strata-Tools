#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
CANDIDATE = "36e044b045bf18e35e3089a9527fc9c86c57ee88"
REVIEWER = "9ba7a8a6-9973-4bce-8a66-93acde030932"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    review = json.loads((ROOT / "N-final-review.json").read_text(encoding="utf-8"))
    gate = json.loads((ROOT / "merge-gate-semantic-run-checks.json").read_text(encoding="utf-8"))
    if review.get("verdict") != "INTEGRATION_APPROVED" or review.get("candidateTip") != CANDIDATE:
        raise RuntimeError("N verdict/candidate mismatch")
    if gate.get("result") != "pass" or gate.get("blockers") or gate.get("notRun"):
        raise RuntimeError("semantic gate не PASS")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate"), text=True, encoding="utf-8", check=True, capture_output=True).stdout.strip()
    if head != CANDIDATE:
        raise RuntimeError(f"HEAD {head} != {CANDIDATE}")
    for name in ("merge-plan-final.json", "merge-plan-semantic.json"):
        path = ROOT / name
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan["acceptance"] = {
            "status": "accepted",
            "gateResult": "pass",
            "reviewer": REVIEWER,
            "date": "2026-11-25",
            "candidateCommitRef": CANDIDATE,
            "notes": "N INTEGRATION_APPROVED; semantic --run-checks PASS 7/7; overrides schema-author и schema-warning-code приняты N; performance warning сохранён.",
        }
        path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    approval = {
        "ok": True,
        "taskId": "UPSTREAM-2AF30CCA",
        "candidate": CANDIDATE,
        "ours": "996eb9195b1790f954dd48f50be27893cae93937",
        "upstream": "2af30ccaa0729177c4725ee2073f72bf550e2f86",
        "mergeBase": "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6",
        "reviewer": REVIEWER,
        "reviewVerdict": review["verdict"],
        "reviewSha256": sha(ROOT / "N-final-review.md"),
        "reviewJsonSha256": sha(ROOT / "N-final-review.json"),
        "semanticGate": "pass",
        "semanticGateSha256": sha(ROOT / "merge-gate-semantic-run-checks.json"),
        "toolOverrides": review["toolOverrides"],
        "performanceWarning": "200k raw median tg -2.24%, order-adjusted -1.58%, reverse pair +0.54%; no_confirmed_regression",
        "authorization": "Утверждённый план distant-crest-wolf и явное разрешение пользователя на commits/push/ff-only merge.",
    }
    (ROOT / "promotion-approval.json").write_text(json.dumps(approval, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "candidate": CANDIDATE, "review": review["verdict"], "gate": gate["result"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
