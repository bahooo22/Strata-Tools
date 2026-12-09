from __future__ import annotations

import importlib.util
import json
import os
import pathlib

GATE_PATH = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/q35_prefix_cache_gate_2026-11-26.py")
SPEC = importlib.util.spec_from_file_location("q35_prefix_gate", GATE_PATH)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def engine(candidate: bool, prefix: int, log_tag: str):
    exe, root = (GATE.CAND_EXE, GATE.CAND_ROOT) if candidate else (GATE.BASE_EXE, GATE.BASE_ROOT)
    env = dict(os.environ)
    env["STRATA_Q35_PREFIX_CACHE"] = str(prefix)
    env["STRATA_ENGINE_STALL_S"] = "120"
    if candidate and prefix:
        env["STRATA_Q36_CKPT_N"] = os.environ.get("PREFIX_GATE_CKPT_N", "4")
        env["STRATA_Q36_CKPT_EVERY"] = "4096"
    else:
        for key in ("STRATA_Q36_CKPT_TRACE", "STRATA_Q36_CKPT_N", "STRATA_Q36_CKPT_EVERY"):
            env.pop(key, None)
    args = ["--native", str(GATE.MODEL), "--max-context", "32768", "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--kv-type", "q4_0", "--super-chunk", "8", "--mtp", "0",
            "--fa", "-2", "--fa-tile", "4", "--vram-reserve-mib", "512", "--att-mb", "256"]
    GATE.barrier()
    log = GATE.OUT / f"{log_tag}-engine.log"
    return GATE.Eng(str(exe), args, env=env, log=str(log)), env, log


def request(candidate: bool, prefix: int, ids: list[int], tag: str,
            run_id: str) -> dict[str, object]:
    started = GATE.iso_now()
    eng, env, log = engine(candidate, prefix, tag)
    try:
        result = GATE.request(eng, ids, 32)
    finally:
        eng.close()
    result.update({"candidate": candidate, "prefix": prefix, "tag": tag, "runId": run_id,
                   "startedAt": started, "finishedAt": GATE.iso_now(),
                   "harnessSha256": GATE.sha256_file(pathlib.Path(__file__)),
                   "candidateExeSha256": GATE.exe_sha(GATE.CAND_EXE),
                   "baselineExeSha256": GATE.exe_sha(GATE.BASE_EXE),
                   "env": GATE.relevant_env(env), "engineArtifact": GATE.artifact_record(log)})
    return result


def metrics_ok(row: dict[str, object]) -> bool:
    return (len(row.get("tokens") or []) == 32 and bool(row.get("done"))
            and row.get("fresh") is not None and row.get("ttft") is not None)


def main() -> int:
    started = GATE.iso_now()
    run_id = os.environ.get("PREFIX_GATE_RUN_ID") or GATE.new_run_id()
    ids = GATE.token_ids(160000)
    long_ids = ids[:24000]
    base_default = request(False, 0, long_ids, "default-off-base", run_id)
    cand_default = request(True, 0, long_ids, "default-off-candidate", run_id)
    default_ok = (metrics_ok(base_default) and metrics_ok(cand_default)
                  and base_default["tokens"] == cand_default["tokens"]
                  and base_default["resume"] in (None, 0) and cand_default["resume"] in (None, 0)
                  and base_default["fresh"] == cand_default["fresh"] == 24000)
    short_ids = ids[:7000]
    base_short = request(False, 0, short_ids, "fallback-base", run_id)
    cand_short = request(True, 1, short_ids, "fallback-candidate", run_id)
    fallback_ok = (metrics_ok(base_short) and metrics_ok(cand_short)
                   and base_short["tokens"] == cand_short["tokens"]
                   and base_short["resume"] is None and base_short["fresh"] == 7000
                   and cand_short["resume"] == 0 and cand_short["fresh"] == 7000)
    records = {"baseDefault": base_default, "candidateDefault": cand_default,
               "baseShort": base_short, "candidateShort": cand_short}
    report = {"ok": bool(default_ok and fallback_ok), "defaultOffOk": bool(default_ok),
              "fullPrefillFallbackOk": bool(fallback_ok), "records": records}
    raw_paths = [pathlib.Path(row["engineArtifact"]["path"]) for row in records.values()]
    GATE.save_stage_report("default-off-fallback", "default-then-fallback", started,
                           report, raw_paths, run_id)
    print(json.dumps({"ok": report["ok"], "defaultOffOk": default_ok,
                      "fallbackOk": fallback_ok}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
