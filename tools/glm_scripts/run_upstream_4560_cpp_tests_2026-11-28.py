from __future__ import annotations

import datetime
import json
import pathlib
import subprocess

BUILD = pathlib.Path(r"F:/tmp/upstream-0.2.23-build")
CANDIDATE = pathlib.Path(r"E:/tmp/cand-upstream-4560d0379")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/upstream-4560d0379-cpp-tests")
TESTS = (
    ("q36_prompt_route_test", BUILD / "q36_prompt_route_test.exe", []),
    ("q36_metadata_test", BUILD / "q36_metadata_test.exe", []),
    ("file_expert_source_test", BUILD / "file_expert_source_test.exe", []),
    ("expert_layout_test", BUILD / "expert_layout_test.exe", [str(CANDIDATE / "engine/tests/data/native_experts")]),
    ("dot_x4_test", BUILD / "dot_x4_test.exe", []),
    ("tail_skip_default_test", BUILD / "tail_skip_default_test.exe", []),
    ("ink_draft_rule_test", BUILD / "ink_draft_rule_test.exe", []),
    ("ink_sm120_table_test", BUILD / "ink_sm120_table_test.exe", []),
    ("strata_reader_layout_test", BUILD / "src/inkling2/strata_reader_layout_test.exe", []),
    ("ink_vision_policy_test", BUILD / "src/inkling2/ink_vision_policy_test.exe", []),
    ("ink_tail_skip_test", BUILD / "src/inkling2/ink_tail_skip_test.exe", []),
)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, exe, args in TESTS:
        started = datetime.datetime.now().astimezone().isoformat()
        result = subprocess.run([str(exe), *args], cwd=BUILD, text=True, encoding="utf-8", errors="replace",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        ended = datetime.datetime.now().astimezone().isoformat()
        log = OUT / f"{name}.log"
        log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
        rows.append({"name": name, "exe": str(exe), "rc": result.returncode, "startedAt": started,
                     "endedAt": ended, "log": str(log)})
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    report = {"ok": all(row["rc"] == 0 for row in rows), "tests": len(rows), "rows": rows}
    (OUT / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
