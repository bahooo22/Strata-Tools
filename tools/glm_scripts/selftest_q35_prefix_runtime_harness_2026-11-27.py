from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import pathlib
import shutil
import sys
import tempfile

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
SPEC = importlib.util.spec_from_file_location(
    "q35_prefix_summarizer", SCRIPTS / "summarize_q35_prefix_runtime_2026-11-27.py")
SUM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SUM)
REPAIR_SPEC = importlib.util.spec_from_file_location(
    "q35_prefix_repair", SCRIPTS / "repair_q35_prefix_incomplete_archive_2026-11-27.py")
REPAIR = importlib.util.module_from_spec(REPAIR_SPEC)
REPAIR_SPEC.loader.exec_module(REPAIR)
RUN_SPEC = importlib.util.spec_from_file_location(
    "q35_prefix_runner", SCRIPTS / "run_q35_prefix_runtime_long_2026-11-27.py")
RUN = importlib.util.module_from_spec(RUN_SPEC)
RUN_SPEC.loader.exec_module(RUN)


def iso(value: float) -> str:
    return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).isoformat()


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path: pathlib.Path) -> dict[str, object]:
    return {"path": str(path), "exists": True, "bytes": path.stat().st_size,
            "mtime": iso(path.stat().st_mtime), "sha256": sha(path)}


def write_json(path: pathlib.Path, data: dict[str, object]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_fixture(root: pathlib.Path) -> dict[str, object]:
    root.mkdir(parents=True, exist_ok=True)
    master = root / "master.txt"
    master.write_text("x" * 200, encoding="utf-8")
    instruction = "Explain the fixture."
    chars = 100
    prompt_sha = hashlib.sha256((master.read_text(encoding="utf-8")[:chars] + "\n" + instruction).encode("utf-8")).hexdigest()
    token_ids_sha = hashlib.sha256(b"1,2,3,4").hexdigest()
    harness_sha = hashlib.sha256(b"harness").hexdigest()
    cand_sha = hashlib.sha256(b"candidate").hexdigest()
    base_sha = hashlib.sha256(b"baseline").hexdigest()
    model = str(root / "model.gguf")
    preflight = {
        "capturedAt": iso(datetime.datetime.now(datetime.timezone.utc).timestamp() - 30),
        "model": model,
        "candidate": {"exe": str(root / "candidate.exe"), "serverRoot": str(root / "cand-root"),
                      "exeSha256": cand_sha},
        "baseline": {"exe": str(root / "baseline.exe"), "serverRoot": str(root / "base-root"),
                     "exeSha256": base_sha},
        "harness": {"stageHarnessSha256": {"single-prompt": harness_sha}},
    }
    write_json(root / "preflight.json", preflight)
    for order, candidates in (("AB", (False, True)), ("BA", (True, False))):
        directory = root / order.lower()
        directory.mkdir(parents=True, exist_ok=True)
        run_id = "run-" + order.lower()
        rows = []
        all_records = []
        for sequence, candidate in enumerate(candidates):
            label = "%s-%s" % (order.lower(), "cand" if candidate else "base")
            engine = directory / (label + "-engine.log")
            console = directory / (label + ".log")
            answer = directory / (label + "-answer.json")
            config = directory / (label + "-engine-config.json")
            resources = directory / (label + "-resources.json")
            provenance = directory / (label + "-provenance.json")
            engine.write_text(
                "[strata] reading the prompt: 1,000 tokens, 1 s so far\n"
                "[strata] reading the prompt: 1,000 of 1,000 tokens, 1 s so far\n"
                "n 1000 ms (1000.0 tok/s), 256 generated in 16000 ms (16.0 tok/s)\n",
                encoding="utf-8")
            console.write_text(
                "RESULT pp=1000.0 tg=16.0 prefill_ms=1000 gen_ms=16000 chars=100\n",
                encoding="utf-8")
            write_json(answer, {"content": "same answer", "finishReason": "length",
                                "usage": {"prompt_tokens": 1000, "completion_tokens": 256}})
            env = {"STRATA_Q35_PREFIX_CACHE": "1" if candidate else "0",
                   "STRATA_ENGINE_STALL_S": "120"}
            if candidate:
                env.update({"STRATA_Q36_CKPT_N": "4", "STRATA_Q36_CKPT_EVERY": "4096"})
            args = ["--native", model, "--max-context", "163840", "--chunk", "128", "--batch", "1",
                    "--prefill", "2048", "--kv-type", "q4_0", "--super-chunk", "8", "--mtp", "0",
                    "--fa", "-2", "--fa-tile", "4", "--vram-reserve-mib", "512", "--att-mb", "256"]
            write_json(config, {"exe": preflight["candidate" if candidate else "baseline"]["exe"],
                                "server_root": preflight["candidate" if candidate else "baseline"]["serverRoot"],
                                "args": args, "port": 8186, "log": str(engine), "env": env})
            peaks = {"vramMiB": 7050 if candidate else 7000,
                     "ramMiB": 20100 if candidate else 20000, "foreignStrata": False}
            samples = [{"at": 1.0, "vramMiB": peaks["vramMiB"], "ramMiB": peaks["ramMiB"],
                        "foreignStrata": False}]
            write_json(resources, {"peaks": peaks, "samples": samples})
            base_artifacts = {"config": artifact(config), "engine": artifact(engine),
                              "answer": artifact(answer)}
            started_at = iso(datetime.datetime.now(datetime.timezone.utc).timestamp() - 10)
            finished_at = iso(datetime.datetime.now(datetime.timezone.utc).timestamp())
            write_json(provenance, {"runId": run_id, "startedAt": started_at,
                                    "finishedAt": finished_at, "order": order, "status": "ok",
                                    "master": str(master), "chars": chars,
                                    "instruction": instruction, "maxTokens": 256,
                                    "promptSha256": prompt_sha, "tokenIdsSha256": token_ids_sha,
                                    "env": env, **base_artifacts})
            artifacts = {"answer": base_artifacts["answer"], "config": base_artifacts["config"],
                         "engine": base_artifacts["engine"], "console": artifact(console),
                         "resources": artifact(resources), "provenance": artifact(provenance)}
            all_records.extend(artifacts.values())
            rows.append({
                "window": "160k", "candidate": candidate, "rc": 0, "pp": 1000.0, "tg": 16.0,
                "prefillMs": 1000, "genMs": 16000, "generated": 256, "promptTokens": 1000,
                "answer": "same answer", "peaks": peaks, "samples": samples,
                "log": str(console), "engineLog": str(engine), "configLog": str(config),
                "resourcesLog": str(resources), "provenanceLog": str(provenance),
                "configPresent": True, "env": env, "runId": run_id,
                "startedAt": started_at, "finishedAt": finished_at,
                "harnessSha256": harness_sha, "candidateExeSha256": cand_sha,
                "baselineExeSha256": base_sha, "order": order, "sequence": sequence,
                "master": str(master), "chars": chars, "instruction": instruction,
                "maxTokens": 256, "ringDepth": 4, "promptSha256": prompt_sha,
                "tokenIdsSha256": token_ids_sha, "artifacts": artifacts,
                "rawSetId": SUM.raw_set_id(artifacts),
            })
        report = {"ok": True, "rows": rows,
                  "verdict": {"ok": True, "windows": {"160k": {
                      "ok": True, "runsOk": True, "resourcesOk": True,
                      "answersEqual": True, "deltaPpPct": 0.0, "deltaTgPct": 0.0}}},
                  "instruction": instruction, "maxTokens": 256, "ringDepth": 4,
                  "runId": run_id, "stage": "single-prompt",
                  "startedAt": iso(datetime.datetime.now(datetime.timezone.utc).timestamp() - 20),
                  "finishedAt": iso(datetime.datetime.now(datetime.timezone.utc).timestamp()),
                  "harnessSha256": harness_sha, "candidateExeSha256": cand_sha,
                  "baselineExeSha256": base_sha, "order": order, "rawRecords": all_records}
        write_json(directory / "summary-single-prompt.json", report)
    return preflight


def evaluate(root: pathlib.Path, preflight: dict[str, object]) -> dict[str, object]:
    return SUM.single_window("160k", ("ab", "ba"), root, preflight)


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory(prefix="q35-harness-selftest-") as tmp:
        base = pathlib.Path(tmp)
        root = base / "correct"
        preflight = make_fixture(root)
        results.append({"case": "correct-fixture", "ok": evaluate(root, preflight).get("ok") is True})

        root = base / "per-order-delta-noise"
        preflight = make_fixture(root)
        for order in ("ab", "ba"):
            path = root / order / "summary-single-prompt.json"
            report = json.loads(path.read_text(encoding="utf-8"))
            report["ok"] = False
            report["verdict"]["ok"] = False
            report["verdict"]["windows"]["160k"]["ok"] = False
            write_json(path, report)
        results.append({"case": "per-order-delta-noise", "ok": evaluate(root, preflight).get("ok") is True})

        root = base / "prompt-of-fallback"
        root.mkdir()
        engine = root / "engine.log"
        engine.write_text(
            "[strata] reading the prompt: 1,000 of 1,000 tokens, 1 s so far\n"
            "n 1000 ms (1000.0 tok/s), 256 generated in 16000 ms (16.0 tok/s)\n",
            encoding="utf-8")
        parsed, error = SUM.parse_engine(engine)
        results.append({"case": "prompt-of-fallback", "ok": bool(parsed and parsed["promptTokens"] == 1000)})

        root = base / "copied"
        preflight = make_fixture(root)
        shutil.copy2(root / "ab/summary-single-prompt.json", root / "ba/summary-single-prompt.json")
        results.append({"case": "copied-ab-to-ba", "ok": evaluate(root, preflight).get("ok") is False})

        root = base / "stale-harness"
        preflight = make_fixture(root)
        path = root / "ab/summary-single-prompt.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["harnessSha256"] = "0" * 64
        write_json(path, report)
        results.append({"case": "stale-harness-sha", "ok": evaluate(root, preflight).get("ok") is False})

        root = base / "partial-json"
        preflight = make_fixture(root)
        (root / "ba/summary-single-prompt.json").write_text("{broken", encoding="utf-8")
        results.append({"case": "partial-json", "ok": evaluate(root, preflight).get("ok") is False})

        root = base / "different-prompt"
        preflight = make_fixture(root)
        path = root / "ba/summary-single-prompt.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["rows"][0]["promptSha256"] = "f" * 64
        write_json(path, report)
        results.append({"case": "different-prompt", "ok": evaluate(root, preflight).get("ok") is False})

        root = base / "different-env"
        preflight = make_fixture(root)
        path = root / "ba/summary-single-prompt.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["rows"][0]["env"]["STRATA_ENGINE_STALL_S"] = "999"
        write_json(path, report)
        results.append({"case": "different-env", "ok": evaluate(root, preflight).get("ok") is False})

        root = base / "broken-archive-paths"
        preflight = make_fixture(root)
        path = root / "ba/summary-single-prompt.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["rows"][0]["artifacts"]["engine"]["path"] = str(root / "missing-engine.log")
        write_json(path, report)
        results.append({"case": "broken-archive-paths", "ok": evaluate(root, preflight).get("ok") is False})

        archive_root = base / "archive-repair"
        shutil.copytree(SUM.ROOT / REPAIR.ARCHIVE, archive_root / REPAIR.ARCHIVE)

        def archive_snapshot() -> dict[str, str]:
            return {str(path.relative_to(archive_root)): sha(path)
                    for path in archive_root.rglob("*") if path.is_file()}

        before_archive = archive_snapshot()
        check = REPAIR.repair(archive_root, REPAIR.ARCHIVE, False, False)
        after_check = archive_snapshot()
        applied = REPAIR.repair(archive_root, REPAIR.ARCHIVE, True, True)
        repeated = REPAIR.repair(archive_root, REPAIR.ARCHIVE, False, False)
        archived = json.loads((archive_root / REPAIR.ARCHIVE / "summary-single-prompt.json").read_text(encoding="utf-8"))
        paths_ok = all(pathlib.Path(row["engineLog"]).is_file() for row in archived["rows"])
        configs_ok = all(json.loads(pathlib.Path(row["configLog"]).read_text(encoding="utf-8"))["log"] == row["engineLog"]
                         for row in archived["rows"])
        results.append({"case": "archive-repair", "ok": bool(
            before_archive == after_check and check["changed"] and applied["changed"]
            and not repeated["changed"] and archived["excluded"] is True and paths_ok and configs_ok)})

        runner_root = base / "runner-interrupt"
        runner_root.mkdir()
        write_json(runner_root / "runtime-summary.json", {"ok": True, "status": "finished"})
        write_json(runner_root / "long-run-result.json", {"ok": True, "status": "finished"})
        old_root, old_stage, old_argv = RUN.ROOT, RUN.run_stage, sys.argv

        def interrupt_stage(*args, **kwargs):
            raise KeyboardInterrupt("selftest interrupt")

        try:
            RUN.ROOT = runner_root
            RUN.run_stage = interrupt_stage
            sys.argv = ["runner", "--singles-only", "--no-summary"]
            interrupted = False
            try:
                RUN.main()
            except KeyboardInterrupt:
                interrupted = True
        finally:
            RUN.ROOT, RUN.run_stage, sys.argv = old_root, old_stage, old_argv
        current_result = json.loads((runner_root / "long-run-result.json").read_text(encoding="utf-8"))
        current_summary = runner_root / "runtime-summary.json"
        current_ok = (not current_summary.exists()
                      or json.loads(current_summary.read_text(encoding="utf-8")).get("ok") is False)
        archived_pass = any(json.loads(path.read_text(encoding="utf-8")).get("ok") is True
                            for path in (runner_root / "runner-archive").rglob("runtime-summary.json"))
        ledger = [json.loads(line) for line in (runner_root / "long-run-ledger.jsonl").read_text(encoding="utf-8").splitlines()]
        statuses = {row.get("status") for row in ledger}
        results.append({"case": "runner-interrupt", "ok": bool(
            interrupted and current_result.get("ok") is False and current_result.get("interrupted") is True
            and current_ok and archived_pass and {"running", "interrupted"}.issubset(statuses))})

    ok = all(row["ok"] for row in results)
    print(json.dumps({"ok": ok, "results": results}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
