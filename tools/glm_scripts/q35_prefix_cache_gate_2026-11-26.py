from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
OUT = pathlib.Path(os.environ.get("PREFIX_GATE_OUT", r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/prefix-runtime"))
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
BASE_EXE = pathlib.Path(r"F:/tmp/q35-hybrid-base-build/strata-q36.exe")
CAND_EXE = pathlib.Path(r"F:/tmp/q35-prefix-boundary-build/strata-q36.exe")
BASE_ROOT = pathlib.Path(r"E:/tmp/workflow-q35-hybrid-base/terminal")
CAND_ROOT = pathlib.Path(r"E:/tmp/cand-q35-prefix-boundary/terminal")
HARNESS_DIR = CAND_ROOT / "tools/qwen35"
MASTER = pathlib.Path(r"E:/tmp/master.txt")
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")

sys.path.insert(0, str(pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/tools")))
from strata_tokenizer import Tokenizer
sys.path.insert(0, str(HARNESS_DIR))
from q36_harness import Eng

_spec = importlib.util.spec_from_file_location("route_matrix", SCRIPTS / "q35_route_matrix_2026-11-25.py")
_route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_route)
barrier = _route.barrier

_res_spec = importlib.util.spec_from_file_location("vram_reclaim_accept", SCRIPTS / "q35_vram_reclaim_accept_2026-11-26.py")
_res = importlib.util.module_from_spec(_res_spec)
_res_spec.loader.exec_module(_res)
sample_resources = _res.sample_resources
_TOKENIZER = None
_EXE_SHA = {}
RELEVANT_ENV_PREFIXES = ("STRATA_", "PREFIX_GATE_")


def iso_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def output_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value or "")


def new_run_id() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exe_sha(path: pathlib.Path) -> str:
    key = str(pathlib.Path(path).resolve())
    if key not in _EXE_SHA:
        _EXE_SHA[key] = sha256_file(path)
    return _EXE_SHA[key]


def relevant_env(env: dict[str, str]) -> dict[str, str]:
    excluded = {"PREFIX_GATE_OUT", "PREFIX_GATE_RUN_ID"}
    return {key: value for key, value in sorted(env.items())
            if key not in excluded and (key.startswith(RELEVANT_ENV_PREFIXES)
                                        or key == "CUDA_VISIBLE_DEVICES")}


def artifact_record(path: pathlib.Path) -> dict[str, object]:
    p = pathlib.Path(path)
    rec: dict[str, object] = {"path": str(p), "exists": p.is_file()}
    if p.is_file():
        rec.update(bytes=p.stat().st_size, mtime=iso_from_timestamp(p.stat().st_mtime),
                   sha256=sha256_file(p))
    return rec


def iso_from_timestamp(value: float) -> str:
    return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).isoformat()


def raw_records(paths) -> list[dict[str, object]]:
    return [artifact_record(pathlib.Path(path)) for path in paths]


def stage_metadata(stage: str, order: str, started: str, finished: str,
                   run_id: str | None = None,
                   harness_path: pathlib.Path | None = None) -> dict[str, object]:
    return {"runId": run_id or os.environ.get("PREFIX_GATE_RUN_ID") or new_run_id(), "stage": stage,
            "startedAt": started, "finishedAt": finished,
            "harnessSha256": sha256_file(harness_path or pathlib.Path(__file__)),
            "candidateExeSha256": exe_sha(CAND_EXE), "baselineExeSha256": exe_sha(BASE_EXE),
            "order": order}


def save_stage_report(stage: str, order: str, started: str, report: dict[str, object],
                      raw_paths, run_id: str | None = None,
                      harness_path: pathlib.Path | None = None) -> dict[str, object]:
    finished = iso_now()
    report.update(stage_metadata(stage, order, started, finished, run_id, harness_path))
    report["rawRecords"] = raw_records(raw_paths)
    path = OUT / f"summary-{stage}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def tokenizer():
    global _TOKENIZER
    if _TOKENIZER is None:
        _TOKENIZER = Tokenizer.from_gguf(str(MODEL))
    return _TOKENIZER


def token_ids(chars: int) -> list[int]:
    return tokenizer().encode(MASTER.read_text(encoding="utf-8", errors="replace")[:chars])


def prompt_hashes(master: pathlib.Path, chars: int, instruction: str) -> dict[str, object]:
    text = master.read_text(encoding="utf-8", errors="replace")[:chars] + "\n" + instruction
    ids = tokenizer().encode(text)
    return {"master": str(master), "chars": chars, "instruction": instruction,
            "promptSha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "tokenIdsSha256": hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode("ascii")).hexdigest(),
            "promptTokens": len(ids)}


def request(eng: Eng, ids: list[int], n: int) -> dict[str, object]:
    started = time.time()
    eng.send("GEN %d deterministic=1 %s" % (n, ",".join(map(str, ids))))
    tokens = []
    resume = None
    fresh = None
    ttft = None
    done = None
    while True:
        line = eng.line(timeout=600)
        if line is None:
            raise RuntimeError("engine ended")
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line.startswith("RESUME "):
            resume = int(line.split()[1])
        elif line.startswith("PP "):
            fields = line.split()
            fresh = int(fields[2])
        elif line.startswith("T "):
            if ttft is None:
                ttft = time.time() - started
            tokens.append(int(line.split()[1]))
        elif line.startswith("DONE"):
            done = line
            break
    return {"tokens": tokens, "resume": resume, "fresh": fresh, "ttft": ttft, "wall": time.time() - started, "done": done}


def engine(candidate: bool, ctx: int, mtp: int = 0, batch: int = 1, log_tag: str | None = None,
           prefill: int = 2048, super_chunk: int = 8) -> Eng:
    exe, root = (CAND_EXE, CAND_ROOT) if candidate else (BASE_EXE, BASE_ROOT)
    env = dict(os.environ)
    env["STRATA_Q35_PREFIX_CACHE"] = "1" if candidate else "0"
    if candidate:
        env["STRATA_Q36_CKPT_TRACE"] = "1"
        env["STRATA_Q36_CKPT_N"] = os.environ.get("PREFIX_GATE_CKPT_N", "4")
        env["STRATA_Q36_CKPT_EVERY"] = "4096"
    else:
        for key in ("STRATA_Q36_CKPT_TRACE", "STRATA_Q36_CKPT_N", "STRATA_Q36_CKPT_EVERY"):
            env.pop(key, None)
    env["STRATA_ENGINE_STALL_S"] = "120"
    args = ["--native", str(MODEL), "--max-context", str(ctx), "--chunk", "128", "--batch", str(batch),
            "--prefill", str(prefill), "--kv-type", "q4_0", "--super-chunk", str(super_chunk), "--mtp", str(mtp),
            "--fa", "-2", "--fa-tile", "4", "--vram-reserve-mib", "512", "--att-mb", "256"]
    barrier()
    suffix = f"-{log_tag}" if log_tag else ""
    log = OUT / f"{'candidate' if candidate else 'base'}-ctx{ctx}-mtp{mtp}{suffix}-engine.log"
    return Eng(str(exe), args, env=env, log=str(log))


def correctness() -> dict[str, object]:
    started = iso_now()
    ids = token_ids(160000)
    a = ids[:24000]
    scenarios = {
        "extension": a + ids[24000:25000],
        "edit": a[:20000] + [ids[20000] + 1] + ids[20001:25000],
        "regenerate": a,
        "branch": a[:18000] + ids[24000:25000],
    }
    results = {}
    for candidate in (False, True):
        eng = engine(candidate, 32768)
        try:
            request(eng, a, 32)
            results[candidate] = {name: request(eng, prompt, 32) for name, prompt in scenarios.items()}
        finally:
            eng.close()
    equal = {name: results[False][name]["tokens"] == results[True][name]["tokens"] for name in scenarios}
    metrics_ok = all(len(row["tokens"]) == 32 and row["done"] and row["fresh"] is not None
                     and row["ttft"] is not None
                     for side in (False, True) for row in results[side].values())
    reuse_ok = all(results[True][name]["resume"] == 16384 for name in scenarios)
    report = {"ok": all(equal.values()) and metrics_ok and reuse_ok, "equal": equal,
              "metricsOk": metrics_ok, "candidateReuseOk": reuse_ok, "expectedResume": 16384,
              "base": results[False], "candidate": results[True],
              "notRun": ["image scenarios", "cancel inside image", "active batch decode"]}
    return save_stage_report("correctness", "base-then-candidate", started, report,
                             [OUT / "base-ctx32768-mtp0-engine.log",
                              OUT / "candidate-ctx32768-mtp0-engine.log"])


def long_dialog() -> dict[str, object]:
    started = iso_now()
    ids = token_ids(430000)
    a = ids[:100000]
    edited = a[:90000] + [ids[90000] + 1] + ids[90001:105000]
    rows = {}
    for candidate in (False, True):
        eng = engine(candidate, 163840)
        try:
            request(eng, a, 1)
            rows[candidate] = request(eng, edited, 1)
        finally:
            eng.close()
    equal = rows[False]["tokens"] == rows[True]["tokens"]
    timing_ok = rows[False]["ttft"] is not None and rows[True]["ttft"] is not None and rows[False]["ttft"] > 0
    reduction = (1 - rows[True]["ttft"] / rows[False]["ttft"]) * 100 if timing_ok else None
    saves = list(range(16384, len(a) + 1, 16384))
    ring_depth = int(os.environ.get("PREFIX_GATE_CKPT_N", "4"))
    ring = saves[-ring_depth:]
    expected_resume = max(position for position in ring if position <= 90000)
    resume_ok = rows[True]["resume"] == expected_resume
    report = {"ok": equal and timing_ok and reduction >= 20 and resume_ok, "tokensEqual": equal,
              "ttftReductionPct": reduction, "expectedResume": expected_resume, "ringDepth": ring_depth,
              "base": rows[False], "candidate": rows[True]}
    return save_stage_report("long-dialog", "base-then-candidate", started, report,
                             [OUT / "base-ctx163840-mtp0-engine.log",
                              OUT / "candidate-ctx163840-mtp0-engine.log"])


def batch_request(eng: Eng, ids: list[int], n: int, slot: int) -> dict[str, object]:
    started = time.time()
    eng.send("BGEN %d %d deterministic=1 %s" % (slot, n, ",".join(map(str, ids))))
    tokens: list[int] = []
    resume = None
    fresh = None
    ttft = None
    done = None
    badm = None
    while True:
        line = eng.line(timeout=600)
        if line is None:
            raise RuntimeError("engine ended")
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line.startswith("RESUME "):
            resume = int(line.split()[1])
        elif line.startswith("PP "):
            fresh = int(line.split()[2])
        elif line.startswith("T "):
            if ttft is None:
                ttft = time.time() - started
            tokens.append(int(line.split()[1]))
        elif line.startswith("BT "):
            fields = line.split()
            if int(fields[1]) == slot:
                if ttft is None:
                    ttft = time.time() - started
                tokens.append(int(fields[2]))
        elif line.startswith("DONE"):
            done = line
        elif line.startswith("BADM "):
            badm = line
            if line.split()[2] == "0":
                break
        elif line.startswith("BDONE ") and int(line.split()[1]) == slot:
            break
    return {"tokens": tokens, "resume": resume, "fresh": fresh, "ttft": ttft,
            "wall": time.time() - started, "done": done, "badm": badm}


def mtp2_resume() -> dict[str, object]:
    started = iso_now()
    ids = token_ids(160000)
    primer = ids[:24000]
    edited = primer[:20000] + [ids[20000] + 1] + ids[20001:25000]
    base_eng = engine(False, 32768, mtp=2, log_tag="mtp2")
    try:
        base = request(base_eng, edited, 32)
    finally:
        base_eng.close()
    cand_eng = engine(True, 32768, mtp=2, log_tag="mtp2")
    try:
        request(cand_eng, primer, 32)
        candidate = request(cand_eng, edited, 32)
    finally:
        cand_eng.close()
    metrics_ok = all(len(row["tokens"]) == 32 and row["done"] and row["fresh"] is not None
                     and row["ttft"] is not None for row in (base, candidate))
    expected_fresh = len(edited) - 16384
    report = {"ok": metrics_ok and base["tokens"] == candidate["tokens"]
              and candidate["resume"] == 16384 and candidate["fresh"] == expected_fresh,
              "metricsOk": metrics_ok, "tokensEqual": base["tokens"] == candidate["tokens"],
              "expectedFresh": expected_fresh, "base": base, "candidate": candidate}
    return save_stage_report("mtp2-resume", "base-then-candidate", started, report,
                             [OUT / "base-ctx32768-mtp2-mtp2-engine.log",
                              OUT / "candidate-ctx32768-mtp2-mtp2-engine.log"])


def cancel_batch_request(eng: Eng, ids: list[int], target: int = 16384, slot: int = 1) -> dict[str, object]:
    eng.send("BGEN %d 1 deterministic=1 %s" % (slot, ",".join(map(str, ids))))
    processed = 0
    fresh = None
    done = None
    badm = None
    tokens = 0
    while True:
        line = eng.line(timeout=600)
        if line is None:
            raise RuntimeError("engine ended")
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line.startswith("PP "):
            fields = line.split()
            processed = int(fields[1])
            fresh = int(fields[2])
            if processed >= fresh:
                raise RuntimeError("STOP target was not reached before final PP")
            if processed == target:
                eng.send("STOP")
        elif line.startswith("T "):
            tokens += 1
        elif line.startswith("DONE"):
            done = line
        elif line.startswith("BADM "):
            badm = line
            fields = line.split()
            if int(fields[1]) == slot and int(fields[2]) == 0:
                break
        elif line.startswith("BDONE ") and int(line.split()[1]) == slot:
            break
    return {"processed": processed, "fresh": fresh, "target": target, "tokens": tokens, "done": done, "badm": badm}


def cancel_resume() -> dict[str, object]:
    started = iso_now()
    ids = token_ids(160000)[:30000]
    cold_eng = engine(True, 32768, batch=2, log_tag="cancel-cold-safe", prefill=256, super_chunk=1)
    try:
        cold = batch_request(cold_eng, ids, 1, 1)
    finally:
        cold_eng.close()
    cand_eng = engine(True, 32768, batch=2, log_tag="cancel-safe", prefill=256, super_chunk=1)
    try:
        cancelled = cancel_batch_request(cand_eng, ids)
        candidate = batch_request(cand_eng, ids, 1, 1)
    finally:
        cand_eng.close()
    metrics_ok = (len(cold["tokens"]) == 1 and len(candidate["tokens"]) == 1
                  and cold["badm"] == "BADM 1 0" and candidate["badm"] == "BADM 1 0"
                  and candidate["ttft"] is not None)
    report = {"ok": metrics_ok and cancelled["done"] is not None and " cancel " in cancelled["done"]
              and cancelled["processed"] >= cancelled["target"] and cancelled["tokens"] == 0
              and cancelled["badm"] == "BADM 1 0" and 0 < cancelled["processed"] < len(ids)
              and candidate["resume"] == cancelled["target"] and candidate["fresh"] == len(ids) - cancelled["target"]
              and cold["tokens"] == candidate["tokens"],
              "metricsOk": metrics_ok, "tokensEqual": cold["tokens"] == candidate["tokens"],
              "cancelled": cancelled, "cold": cold, "candidate": candidate}
    return save_stage_report("cancel", "cold-cancel-resume", started, report,
                             [OUT / "candidate-ctx32768-mtp0-cancel-cold-safe-engine.log",
                              OUT / "candidate-ctx32768-mtp0-cancel-safe-engine.log"])


def batch_copy() -> dict[str, object]:
    started = iso_now()
    ids = token_ids(160000)
    primer = ids[:20000]
    edited = primer[:18000] + [ids[18000] + 1] + primer[18001:20000]
    eng = engine(True, 24576, batch=2, log_tag="batch-copy")
    try:
        request(eng, primer, 1)
        solo = request(eng, edited, 1)
        copied = batch_request(eng, edited, 1, 1)
    finally:
        eng.close()
    metrics_ok = all(len(row["tokens"]) == 1 and row["done"] and row["fresh"] is not None
                     and row["ttft"] is not None for row in (solo, copied))
    expected_fresh = len(edited) - 16384
    report = {"ok": metrics_ok and solo["tokens"] == copied["tokens"]
              and copied["resume"] == 16384 and copied["fresh"] == expected_fresh,
              "metricsOk": metrics_ok, "tokensEqual": solo["tokens"] == copied["tokens"],
              "expectedFresh": expected_fresh, "solo": solo, "copied": copied}
    return save_stage_report("batch-copy", "primer-solo-copy", started, report,
                             [OUT / "candidate-ctx24576-mtp0-batch-copy-engine.log"])


def single_prompt(window_filter: str | None = None, reverse: bool = False,
                  instruction: str = "Reply with one word.", max_tokens: int = 256) -> dict[str, object]:
    started = iso_now()
    run_id = os.environ.get("PREFIX_GATE_RUN_ID") or new_run_id()
    order_name = "BA" if reverse else "AB"
    ring_depth = int(os.environ.get("PREFIX_GATE_CKPT_N", "4"))
    rows = []
    raw_paths = []
    windows = (("160k", 163840, 440000, "E:/tmp/master.txt"),
               ("200k", 204800, 616000, "E:/tmp/master616k.txt"))
    if window_filter is not None:
        windows = tuple(item for item in windows if item[0] == window_filter)
    order = (True, False) if reverse else (False, True)
    for window, ctx, chars, master in windows:
        prompt = prompt_hashes(pathlib.Path(master), chars, instruction)
        for sequence, candidate in enumerate(order):
            point_started = iso_now()
            label = f"single-{window}-{'cand' if candidate else 'base'}"
            exe, root = (CAND_EXE, CAND_ROOT) if candidate else (BASE_EXE, BASE_ROOT)
            answer = OUT / f"{label}-answer.json"
            log = OUT / f"{label}-engine.log"
            config_log = OUT / f"{label}-engine-config.json"
            console_log = OUT / f"{label}.log"
            resources_log = OUT / f"{label}-resources.json"
            provenance_log = OUT / f"{label}-provenance.json"
            for stale in (answer, log, config_log, console_log, resources_log, provenance_log):
                stale.unlink(missing_ok=True)
            argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"),
                    "--exe", str(exe), "--model", str(MODEL), "--port", "8186", "--ctx", str(ctx),
                    "--chars", str(chars), "--master", master, "--super", "8", "--att", "256", "--reserve", "512",
                    "--mtp", "0", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(max_tokens),
                    "--instruction", instruction, "--fa", "-2", "--fa-tile", "4", "--server-root", str(root),
                    "--log", str(log), "--answer-out", str(answer), "--graph", "--no-thinking",
                    "--run-id", run_id, "--started-at", point_started, "--order", order_name,
                    "--prompt-sha256", str(prompt["promptSha256"]),
                    "--token-ids-sha256", str(prompt["tokenIdsSha256"]),
                    "--provenance-out", str(provenance_log)]
            env = dict(os.environ)
            env["STRATA_Q35_PREFIX_CACHE"] = "1" if candidate else "0"
            if candidate:
                env["STRATA_Q36_CKPT_N"] = str(ring_depth)
                env["STRATA_Q36_CKPT_EVERY"] = "4096"
            else:
                for key in ("STRATA_Q36_CKPT_TRACE", "STRATA_Q36_CKPT_N", "STRATA_Q36_CKPT_EVERY"):
                    env.pop(key, None)
            env["STRATA_ENGINE_STALL_S"] = "120"
            barrier()
            peaks = {"vramMiB": 0.0, "ramMiB": 0.0, "foreignStrata": False}
            samples: list[dict[str, object]] = []
            stop = threading.Event()
            sampler = threading.Thread(target=sample_resources, args=(stop, peaks, exe, samples), daemon=True)
            sampler.start()
            rc = 1
            stdout = stderr = ""
            try:
                result = subprocess.run(argv, cwd=root, env=env, text=True, encoding="utf-8",
                                        errors="replace", capture_output=True, timeout=3600)
                rc, stdout, stderr = result.returncode, result.stdout, result.stderr
            except subprocess.TimeoutExpired as exc:
                rc = 124
                stdout = output_text(exc.stdout)
                stderr = output_text(exc.stderr) + "\nsubprocess timeout"
            except Exception as exc:  # noqa: BLE001 - partial point must reach ledger
                rc = 1
                stderr = "%s: %s" % (type(exc).__name__, exc)
            finally:
                stop.set()
                sampler.join(timeout=5)
            console_log.write_text(stdout + stderr, encoding="utf-8", errors="replace")
            resources_log.write_text(json.dumps({"peaks": peaks, "samples": samples},
                                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            match = RESULT.search(stdout)
            engine_text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            prompt_match = re.search(r"reading the prompt:\s*([\d,]+) tokens", engine_text)
            generated_match = re.search(r"(\d+) generated in", engine_text)
            answer_text = None
            if answer.is_file():
                try:
                    answer_text = json.loads(answer.read_text(encoding="utf-8")).get("content")
                except (OSError, ValueError):
                    answer_text = None
            artifacts = {name: artifact_record(path) for name, path in (
                ("answer", answer), ("config", config_log), ("engine", log),
                ("console", console_log), ("resources", resources_log),
                ("provenance", provenance_log))}
            raw_paths.extend(pathlib.Path(rec["path"]) for rec in artifacts.values())
            raw_set_sha = sha256_bytes(json.dumps(artifacts, ensure_ascii=False, sort_keys=True,
                                                  separators=(",", ":")).encode("utf-8"))
            rows.append({"window": window, "candidate": candidate, "rc": rc,
                         "pp": float(match.group(1)) if match else None,
                         "tg": float(match.group(2)) if match else None,
                         "prefillMs": int(match.group(3)) if match else None,
                         "genMs": int(match.group(4)) if match else None,
                         "generated": int(generated_match.group(1)) if generated_match else None,
                         "promptTokens": int(prompt_match.group(1).replace(",", "")) if prompt_match else None,
                         "answer": answer_text, "peaks": peaks, "samples": samples,
                         "log": str(console_log), "engineLog": str(log), "configLog": str(config_log),
                         "resourcesLog": str(resources_log), "provenanceLog": str(provenance_log),
                         "configPresent": config_log.is_file(), "env": relevant_env(env),
                         "runId": run_id, "startedAt": point_started, "finishedAt": iso_now(),
                         "harnessSha256": sha256_file(pathlib.Path(__file__)),
                         "candidateExeSha256": exe_sha(CAND_EXE), "baselineExeSha256": exe_sha(BASE_EXE),
                         "order": order_name, "sequence": sequence,
                         "master": str(master), "chars": chars, "instruction": instruction,
                         "maxTokens": max_tokens, "ringDepth": ring_depth,
                         "promptSha256": prompt["promptSha256"],
                         "tokenIdsSha256": prompt["tokenIdsSha256"],
                         "artifacts": artifacts, "rawSetId": raw_set_sha})
    verdict = {"ok": True, "windows": {}}
    for window, _, _, _ in windows:
        base = next(row for row in rows if row["window"] == window and not row["candidate"])
        cand = next(row for row in rows if row["window"] == window and row["candidate"])
        runs_ok = (base["rc"] == cand["rc"] == 0 and base["pp"] is not None and cand["pp"] is not None
                   and base["tg"] is not None and cand["tg"] is not None)
        if not runs_ok:
            verdict["windows"][window] = {"runsOk": False, "answersEqual": base["answer"] == cand["answer"], "ok": False}
            verdict["ok"] = False
            continue
        delta_pp = (cand["pp"] / base["pp"] - 1) * 100
        delta_tg = (cand["tg"] / base["tg"] - 1) * 100
        base_peaks = base["peaks"]
        cand_peaks = cand["peaks"]
        resources_ok = (not base_peaks["foreignStrata"] and not cand_peaks["foreignStrata"]
                        and base_peaks["vramMiB"] > 0 and cand_peaks["vramMiB"] > 0
                        and base_peaks["ramMiB"] > 0 and cand_peaks["ramMiB"] > 0
                        and cand_peaks["vramMiB"] <= base_peaks["vramMiB"] + 64
                        and cand_peaks["ramMiB"] <= base_peaks["ramMiB"] + 512)
        ok = (base["answer"] and base["answer"] == cand["answer"] and delta_pp >= -1 and delta_tg >= -1
              and resources_ok)
        verdict["windows"][window] = {"deltaPpPct": delta_pp, "deltaTgPct": delta_tg,
                                      "answersEqual": base["answer"] == cand["answer"], "runsOk": True,
                                      "resourcesOk": resources_ok, "basePeaks": base_peaks, "candidatePeaks": cand_peaks,
                                      "ok": ok}
        verdict["ok"] &= ok
    report = {"ok": verdict["ok"], "rows": rows, "verdict": verdict, "instruction": instruction,
              "maxTokens": max_tokens, "ringDepth": ring_depth}
    return save_stage_report("single-prompt", order_name, started, report, raw_paths, run_id)


def selftest_protocol() -> dict[str, object]:
    class FakeEng:
        def __init__(self, lines: list[str]) -> None:
            self.lines = iter(lines)
            self.sent: list[str] = []

        def line(self, timeout: int = 600) -> str | None:
            return next(self.lines, None)

        def send(self, line: str) -> None:
            self.sent.append(line)

    batch_eng = FakeEng(["RESUME 16384", "PP 2048 3616 10 1.0", "T 11",
                         "DONE 1 20000 10 0.1 length 0 0 16384 0 0 0 0 0.0 3616 0",
                         "BADM 1 1", "BT 1 12", "BT 1 13", "BDONE 1 32 length"])
    batch = batch_request(batch_eng, [1, 2, 3], 32, 1)
    batch_one_eng = FakeEng(["RESUME 16384", "PP 3616 3616 10 1.0", "T 11",
                             "DONE 1 20000 10 0.1 length 0 0 16384 0 0 0 0 0.0 3616 0", "BADM 1 0"])
    batch_one = batch_request(batch_one_eng, [1, 2, 3], 1, 1)
    cancel_eng = FakeEng(["PP 16384 30000 10 1.0", "PP 16640 30000 10 1.0", "DONE 0 30000 10 0.0 cancel 0 0 0 0 0 0 0 0.0 16640 0", "BADM 1 0"])
    cancelled = cancel_batch_request(cancel_eng, [1, 2, 3])
    late_cancel_eng = FakeEng(["PP 30000 30000 10 1.0", "DONE 1 30000 10 0.1 length 0 0 0 0 0 0 0 0.0 30000 0", "BADM 1 0"])
    late_rejected = False
    try:
        cancel_batch_request(late_cancel_eng, [1, 2, 3])
    except RuntimeError:
        late_rejected = True
    saves = list(range(16384, 100001, 16384))
    expected_resume = max(position for position in saves[-4:] if position <= 90000)
    ok = (batch["tokens"] == [11, 12, 13] and batch["resume"] == 16384 and batch["fresh"] == 3616
          and batch_one["tokens"] == [11] and batch_one["fresh"] == 3616 and batch_one["badm"] == "BADM 1 0"
          and cancelled["processed"] == 16640 and cancelled["fresh"] == 30000 and cancelled["target"] == 16384
          and cancelled["tokens"] == 0 and cancelled["badm"] == "BADM 1 0"
          and len(cancel_eng.sent) == 2 and cancel_eng.sent[-1] == "STOP" and late_rejected
          and expected_resume == 81920)
    return {"ok": ok, "batch": batch, "batchOne": batch_one, "cancelled": cancelled,
            "lateFinalPpRejected": late_rejected, "expectedResume": expected_resume}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["correctness", "long-dialog", "single-prompt", "mtp2-resume", "cancel", "batch-copy", "all"], default="all")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--window", choices=["160k", "200k"])
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--instruction", default="Reply with one word.")
    ap.add_argument("--max-tokens", type=int, default=256)
    args = ap.parse_args()
    if args.selftest:
        report = selftest_protocol()
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    OUT.mkdir(parents=True, exist_ok=True)
    reports = []
    if args.stage in {"correctness", "all"}:
        reports.append(correctness())
    if args.stage in {"long-dialog", "all"}:
        reports.append(long_dialog())
    if args.stage in {"single-prompt", "all"}:
        reports.append(single_prompt(args.window, args.reverse, args.instruction, args.max_tokens))
    if args.stage in {"mtp2-resume", "all"}:
        reports.append(mtp2_resume())
    if args.stage in {"cancel", "all"}:
        reports.append(cancel_resume())
    if args.stage in {"batch-copy", "all"}:
        reports.append(batch_copy())
    print(json.dumps({"ok": all(report["ok"] for report in reports), "stages": len(reports)}, ensure_ascii=False))
    return 0 if all(report["ok"] for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
