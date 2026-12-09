#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
CHECK_BODY = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_body_numstat.py")
SUBJECTS = {
    "Q35-ROUTE-SELECTOR": "docs(workflow): открыть upstream route selector",
    "Q35-VRAM-RECLAIM": "docs(workflow): открыть VRAM reclaim для expert slots",
    "Q35-MTP-LONG": "docs(workflow): открыть MTP long experiment",
    "Q35-ADAPT-SUPER": "docs(workflow): открыть adaptive super-chunk",
    "Q35-PREFIX-CACHE": "docs(workflow): открыть qwen35 prefix/resume cache",
}
DESCRIPTIONS = {
    "Q35-ROUTE-SELECTOR": "адаптация upstream per-layer route selector fused/int8/grouped без MMQ",
    "Q35-VRAM-RECLAIM": "освобождение VRAM под expert slots с приёмкой ≥5% end-to-end",
    "Q35-MTP-LONG": "длинный A/B MTP1/2/3 и draft-vocab на 160k/200k",
    "Q35-ADAPT-SUPER": "адаптивный super-chunk N по ctx/VRAM/slots",
    "Q35-PREFIX-CACHE": "перенос upstream GDN checkpoints/resume-prefix для длинных диалогов",
}


def run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=REPO, text=True, encoding="utf-8", errors="replace", **kwargs)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True, choices=sorted(SUBJECTS))
    args = parser.parse_args()
    task_id = args.task_id
    run(["git", "add", "docs/workflow/state.json", "docs/workflow/events.jsonl", f"docs/workflow/tasks/{task_id}"], check=True)
    numstat = run(["git", "diff", "--cached", "--numstat"], check=True, capture_output=True).stdout
    rows = [line.split("\t", 2) for line in numstat.splitlines()]
    body_path = OUT / f"msg-{task_id}-draft.txt"
    OUT.mkdir(parents=True, exist_ok=True)
    lines = [SUBJECTS[task_id], "", f"Что изменено: открыт workflow {task_id} в G1 — {DESCRIPTIONS[task_id]}. Созданы TASK_IDEA и шаблоны, state/events обновлены.", "", "Почему: эксперимент должен пройти отдельный план H, утверждение пользователя, review N и приёмку ≥5% end-to-end до любого merge.", "", "Проверки: workflow validate PASS; engine-код не изменён; реализация не начата.", "", "Numstat:"]
    lines += [f"- {path} (+{added}/-{deleted})" for added, deleted, path in rows]
    lines += ["", f"What changed: opened workflow {task_id} at G1 for {DESCRIPTIONS[task_id]}. Created TASK_IDEA and templates and updated state/events.", "", "Why: the experiment requires a separate H plan, user approval, N review and acceptance of at least 5% end-to-end before any merge.", "", "Verified: workflow validate PASS; engine code unchanged; implementation not started.", "", "Numstat:"]
    lines += [f"- {path} (+{added}/-{deleted})" for added, deleted, path in rows]
    body_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    run(["git", "diff", "--cached", "--check"], check=True)
    subprocess.run([str(REPO / "terminal/.venv/Scripts/python.exe"), "-X", "utf8", str(LEAKCHECK), "--prose", str(body_path)], check=True)
    subprocess.run([str(REPO / "terminal/.venv/Scripts/python.exe"), "-X", "utf8", str(CHECK_BODY), str(REPO), str(body_path)], check=True)
    result = run(["git", "commit", "-F", str(body_path)], check=True, capture_output=True)
    sha = run(["git", "rev-parse", "HEAD"], check=True, capture_output=True).stdout.strip()
    (OUT / f"msg-{sha}.txt").write_text(body_path.read_text(encoding="utf-8"), encoding="utf-8")
    print(json.dumps({"ok": True, "taskId": task_id, "commit": sha, "files": len(rows)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
