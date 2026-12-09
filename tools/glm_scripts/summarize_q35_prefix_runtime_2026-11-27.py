from __future__ import annotations

import datetime
import hashlib
import json
import math
import pathlib
import re
import statistics

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/prefix-runtime")
FAST = ("correctness", "mtp2-resume", "cancel", "batch-copy")
SINGLES = {
    "160k": ("single-160k-ab", "single-160k-ba"),
    "200k": ("single-200k-ab", "single-200k-ba"),
}
PP_TG = re.compile(r"(\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)")
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")
PROMPT = re.compile(r"reading the prompt:\s*([\d,]+) tokens")
PROMPT_OF = re.compile(r"reading the prompt:\s*[\d,]+ of ([\d,]+) tokens")
EXPECTED_ARGS = {"--chunk": "128", "--batch": "1", "--prefill": "2048", "--kv-type": "q4_0",
                 "--super-chunk": "8", "--mtp": "0", "--fa": "-2", "--fa-tile": "4",
                 "--vram-reserve-mib": "512", "--att-mb": "256"}


def safe_load(path: pathlib.Path) -> tuple[dict[str, object] | None, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "missing"
    except (OSError, ValueError) as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)
    if not isinstance(data, dict):
        return None, "JSON root is not an object"
    return data, ""


def sha256(path: pathlib.Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def parse_time(value: object) -> datetime.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def iso_time(value: float) -> str:
    return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).isoformat()


def number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def integer(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median received no values")
    return float(statistics.median(values))


def arg_value(args: list[str], flag: str) -> str | None:
    values = [args[index + 1] for index, value in enumerate(args[:-1]) if value == flag]
    return values[-1] if values else None


def norm_path(value: object) -> str:
    return str(pathlib.Path(str(value or "")).resolve()).replace("\\", "/").lower()


def artifact_ok(record: object, root: pathlib.Path) -> tuple[bool, str]:
    if not isinstance(record, dict) or record.get("exists") is not True:
        return False, "artifact missing"
    raw_path = record.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        return False, "artifact path missing"
    path = pathlib.Path(raw_path)
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False, "artifact outside root: %s" % path
    if not path.is_file() or path.is_symlink():
        return False, "artifact is not a regular file: %s" % path
    expected_sha = record.get("sha256")
    if not isinstance(expected_sha, str) or len(expected_sha) != 64:
        return False, "artifact SHA missing: %s" % path
    if sha256(path) != expected_sha:
        return False, "artifact SHA mismatch: %s" % path
    expected_bytes = integer(record.get("bytes"))
    if expected_bytes is None or expected_bytes != path.stat().st_size:
        return False, "artifact size mismatch: %s" % path
    expected_mtime = parse_time(record.get("mtime"))
    if expected_mtime is None:
        return False, "artifact mtime missing: %s" % path
    actual_mtime = datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.timezone.utc)
    if abs((actual_mtime - expected_mtime).total_seconds()) > 2:
        return False, "artifact mtime mismatch: %s" % path
    return True, ""


def raw_records_ok(report: dict[str, object], root: pathlib.Path) -> tuple[bool, str]:
    records = report.get("rawRecords")
    if not isinstance(records, list) or not records:
        return False, "rawRecords missing"
    for record in records:
        ok, reason = artifact_ok(record, root)
        if not ok:
            return False, reason
    return True, ""


def stage_metadata_ok(report: dict[str, object], preflight: dict[str, object], stage: str,
                      summary_path: pathlib.Path, root: pathlib.Path,
                      expected_order: str | None = None) -> tuple[bool, str]:
    run_id = report.get("runId")
    if not isinstance(run_id, str) or not run_id:
        return False, "runId missing"
    started, finished = parse_time(report.get("startedAt")), parse_time(report.get("finishedAt"))
    if started is None or finished is None or finished < started:
        return False, "invalid stage timestamps"
    harness = (preflight.get("harness") or {}).get("stageHarnessSha256") or {}
    key = "cancelRecheck" if stage == "cancel" else stage
    if report.get("harnessSha256") != harness.get(key):
        return False, "harnessSha256 mismatch"
    if report.get("candidateExeSha256") != (preflight.get("candidate") or {}).get("exeSha256"):
        return False, "candidateExeSha256 mismatch"
    if report.get("baselineExeSha256") != (preflight.get("baseline") or {}).get("exeSha256"):
        return False, "baselineExeSha256 mismatch"
    if expected_order is not None and report.get("order") != expected_order:
        return False, "stage order mismatch"
    ok, reason = raw_records_ok(report, root)
    if not ok:
        return False, reason
    for record in report.get("rawRecords") or []:
        mtime = parse_time(record.get("mtime"))
        if mtime is None or mtime < started - datetime.timedelta(seconds=2) or mtime > finished + datetime.timedelta(seconds=2):
            return False, "raw record outside stage time"
    summary_mtime = datetime.datetime.fromtimestamp(summary_path.stat().st_mtime, datetime.timezone.utc)
    if summary_mtime + datetime.timedelta(seconds=2) < finished:
        return False, "summary is older than finishedAt"
    return True, ""


def parse_engine(path: pathlib.Path) -> tuple[dict[str, object] | None, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, str(exc)
    hits = PP_TG.findall(text)
    prompt = PROMPT.search(text) or PROMPT_OF.search(text)
    if not hits or not prompt:
        return None, "engine metrics/prompt missing"
    ms, pp, gen, gms, tg = hits[-1]
    return {"pp": float(pp), "tg": float(tg), "prefillMs": int(ms), "genMs": int(gms),
            "generated": int(gen), "promptTokens": int(prompt.group(1).replace(",", ""))}, ""


def parse_console(path: pathlib.Path) -> tuple[dict[str, object] | None, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, str(exc)
    hits = RESULT.findall(text)
    if not hits:
        return None, "RESULT missing"
    pp, tg, ms, gms, chars = hits[-1]
    return {"pp": float(pp), "tg": float(tg), "prefillMs": int(ms), "genMs": int(gms),
            "chars": int(chars)}, ""


def parse_answer(path: pathlib.Path) -> tuple[dict[str, object] | None, str]:
    data, error = safe_load(path)
    if data is None:
        return None, error
    if not isinstance(data.get("content"), str) or not data["content"]:
        return None, "answer content missing"
    return data, ""


def parse_resources(path: pathlib.Path) -> tuple[dict[str, object] | None, str]:
    data, error = safe_load(path)
    if data is None:
        return None, error
    if not isinstance(data.get("peaks"), dict) or not isinstance(data.get("samples"), list):
        return None, "resources shape invalid"
    return data, ""


def expected_profile(row: dict[str, object], preflight: dict[str, object]) -> tuple[str, str, str]:
    candidate = row.get("candidate") is True
    side = preflight.get("candidate" if candidate else "baseline") or {}
    exe = str(side.get("exe") or "")
    root = str(side.get("serverRoot") or
               ("E:/tmp/cand-q35-prefix-boundary/terminal" if candidate else
                "E:/tmp/workflow-q35-hybrid-base/terminal"))
    return exe, root, str(preflight.get("model") or "")


def profile_ok(row: dict[str, object], window: str, preflight: dict[str, object],
               root: pathlib.Path) -> tuple[bool, str]:
    artifacts = row.get("artifacts")
    if not isinstance(artifacts, dict):
        return False, "artifacts missing"
    ok, reason = artifact_ok(artifacts.get("config"), root)
    if not ok:
        return False, reason
    config, error = safe_load(pathlib.Path(str(artifacts["config"]["path"])))
    if config is None:
        return False, error
    args = config.get("args")
    if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
        return False, "config args invalid"
    ctx = "163840" if window == "160k" else "204800"
    expected_exe, expected_root, expected_model = expected_profile(row, preflight)
    expected = dict(EXPECTED_ARGS, **{"--max-context": ctx})
    candidate = row.get("candidate") is True
    env = row.get("env")
    if not isinstance(env, dict):
        return False, "env missing"
    checks = [
        norm_path(config.get("exe")) == norm_path(expected_exe),
        norm_path(config.get("server_root")) == norm_path(expected_root),
        any(norm_path(item) == norm_path(expected_model) for item in args),
        config.get("port") == 8186,
        "--no-graph" not in args,
        all(arg_value(args, flag) == value for flag, value in expected.items()),
        norm_path(config.get("log")) == norm_path((artifacts.get("engine") or {}).get("path")),
        config.get("env") == env,
        env.get("STRATA_Q35_PREFIX_CACHE") == ("1" if candidate else "0"),
        env.get("STRATA_ENGINE_STALL_S") == "120",
    ]
    if candidate:
        checks.extend([env.get("STRATA_Q36_CKPT_N") == str(row.get("ringDepth")),
                       env.get("STRATA_Q36_CKPT_EVERY") == "4096"])
    else:
        checks.extend([key not in env for key in
                       ("STRATA_Q36_CKPT_TRACE", "STRATA_Q36_CKPT_N", "STRATA_Q36_CKPT_EVERY")])
    if not all(checks):
        return False, "config/env profile mismatch"
    return True, ""


def raw_set_id(artifacts: dict[str, object]) -> str:
    raw = json.dumps(artifacts, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def validate_row(row: object, report: dict[str, object], preflight: dict[str, object],
                 window: str, expected_order: str, expected_sequence: int,
                 root: pathlib.Path) -> tuple[bool, str]:
    if not isinstance(row, dict):
        return False, "row is not an object"
    if row.get("window") != window or row.get("order") != expected_order:
        return False, "row window/order mismatch"
    if row.get("sequence") != expected_sequence or row.get("candidate") is not (expected_sequence == 1 if expected_order == "AB" else expected_sequence == 0):
        return False, "row sequence mismatch"
    for key in ("runId", "harnessSha256", "candidateExeSha256", "baselineExeSha256"):
        if row.get(key) != report.get(key):
            return False, "row metadata mismatch: %s" % key
    started, finished = parse_time(row.get("startedAt")), parse_time(row.get("finishedAt"))
    stage_started, stage_finished = parse_time(report.get("startedAt")), parse_time(report.get("finishedAt"))
    if started is None or finished is None or finished < started:
        return False, "row timestamps invalid"
    if stage_started is None or stage_finished is None or started < stage_started or finished > stage_finished:
        return False, "row outside stage timestamps"
    if integer(row.get("rc")) != 0:
        return False, "row rc is not zero"
    for key in ("pp", "tg"):
        value = number(row.get(key))
        if value is None or value <= 0:
            return False, "invalid %s" % key
    for key in ("prefillMs", "genMs", "promptTokens", "generated"):
        value = integer(row.get(key))
        if value is None or value <= 0:
            return False, "invalid %s" % key
    if row["generated"] < 128:
        return False, "generated < 128"
    for key in ("master", "instruction", "promptSha256", "tokenIdsSha256", "rawSetId"):
        if not isinstance(row.get(key), str) or not row[key]:
            return False, "%s missing" % key
    if integer(row.get("chars")) is None or integer(row.get("maxTokens")) is None or integer(row.get("ringDepth")) is None:
        return False, "prompt settings invalid"
    try:
        master_text = pathlib.Path(str(row["master"])).read_text(encoding="utf-8", errors="replace")
        request_text = master_text[:int(row["chars"])] + "\n" + str(row["instruction"])
    except OSError as exc:
        return False, "prompt master unreadable: %s" % exc
    if hashlib.sha256(request_text.encode("utf-8")).hexdigest() != row["promptSha256"]:
        return False, "promptSha256 mismatch"
    artifacts = row.get("artifacts")
    if not isinstance(artifacts, dict):
        return False, "artifacts missing"
    for name in ("answer", "config", "engine", "console", "resources", "provenance"):
        ok, reason = artifact_ok(artifacts.get(name), root)
        if not ok:
            return False, "%s: %s" % (name, reason)
        mtime = parse_time(artifacts[name].get("mtime"))
        if mtime is None or mtime < started - datetime.timedelta(seconds=2) or mtime > finished + datetime.timedelta(seconds=2):
            return False, "%s outside row timestamps" % name
    if row.get("rawSetId") != raw_set_id(artifacts):
        return False, "rawSetId mismatch"
    engine, error = parse_engine(pathlib.Path(str(artifacts["engine"]["path"])))
    if engine is None:
        return False, error
    for key in ("pp", "tg", "prefillMs", "genMs", "generated", "promptTokens"):
        if key in ("pp", "tg"):
            if abs(float(engine[key]) - float(row[key])) > 0.05:
                return False, "engine %s mismatch" % key
        elif engine[key] != row[key]:
            return False, "engine %s mismatch" % key
    console, error = parse_console(pathlib.Path(str(artifacts["console"]["path"])))
    if console is None:
        return False, error
    for key in ("pp", "tg", "prefillMs", "genMs"):
        if abs(float(console[key]) - float(row[key])) > 0.05:
            return False, "console %s mismatch" % key
    if console["chars"] != len(master_text[:int(row["chars"])]):
        return False, "console chars mismatch"
    answer, error = parse_answer(pathlib.Path(str(artifacts["answer"]["path"])))
    if answer is None:
        return False, error
    if answer["content"] != row.get("answer"):
        return False, "answer mismatch"
    resources, error = parse_resources(pathlib.Path(str(artifacts["resources"]["path"])))
    if resources is None:
        return False, error
    if resources.get("peaks") != row.get("peaks") or resources.get("samples") != row.get("samples"):
        return False, "resources mismatch"
    if not resources["samples"]:
        return False, "resource samples empty"
    for sample in resources["samples"]:
        if not isinstance(sample, dict) or not isinstance(sample.get("foreignStrata"), bool):
            return False, "resource sample shape invalid"
        if sample.get("foreignStrata"):
            return False, "foreign Strata observed"
        if number(sample.get("vramMiB")) is None or number(sample.get("ramMiB")) is None:
            return False, "resource sample values invalid"
    provenance, error = safe_load(pathlib.Path(str(artifacts["provenance"]["path"])))
    if provenance is None:
        return False, error
    for key in ("runId", "order", "master", "chars", "instruction", "maxTokens",
                "promptSha256", "tokenIdsSha256", "env"):
        if provenance.get(key) != row.get(key):
            return False, "provenance %s mismatch" % key
    if provenance.get("status") != "ok":
        return False, "provenance status is not ok"
    prov_started, prov_finished = parse_time(provenance.get("startedAt")), parse_time(provenance.get("finishedAt"))
    if prov_started is None or prov_finished is None or prov_finished < prov_started:
        return False, "provenance timestamps invalid"
    if prov_started < started - datetime.timedelta(seconds=2) or prov_finished > finished + datetime.timedelta(seconds=2):
        return False, "provenance outside row timestamps"
    for name in ("config", "engine", "answer"):
        if provenance.get(name) != artifacts[name]:
            return False, "provenance %s artifact mismatch" % name
    ok, reason = profile_ok(row, window, preflight, root)
    if not ok:
        return False, reason
    return True, ""


def env_parity(rows: list[dict[str, object]]) -> bool:
    if len(rows) != 4:
        return False
    ignored = {"STRATA_Q35_PREFIX_CACHE", "STRATA_Q36_CKPT_TRACE",
               "STRATA_Q36_CKPT_N", "STRATA_Q36_CKPT_EVERY"}
    normalized = [{key: value for key, value in row.get("env", {}).items() if key not in ignored}
                  for row in rows]
    return all(item == normalized[0] for item in normalized[1:])


def resources_ok(base: dict[str, object], cand: dict[str, object]) -> bool:
    for row in (base, cand):
        peaks = row.get("peaks") or {}
        if peaks.get("foreignStrata") is not False:
            return False
        if number(peaks.get("vramMiB")) is None or number(peaks.get("vramMiB")) <= 0:
            return False
        if number(peaks.get("ramMiB")) is None or number(peaks.get("ramMiB")) <= 0:
            return False
    return (cand["peaks"]["vramMiB"] <= base["peaks"]["vramMiB"] + 64
            and cand["peaks"]["ramMiB"] <= base["peaks"]["ramMiB"] + 512)


def single_window(window: str, dirs: tuple[str, str], root: pathlib.Path | None = None,
                  preflight: dict[str, object] | None = None) -> dict[str, object]:
    root = root or ROOT
    preflight = preflight or {}
    orders: dict[str, object] = {}
    rows: list[dict[str, object]] = []
    try:
        for order, dirname in zip(("AB", "BA"), dirs):
            summary_path = root / dirname / "summary-single-prompt.json"
            report, error = safe_load(summary_path)
            if report is None:
                orders[order] = {"present": False, "dataOk": False, "error": error}
                continue
            ok, reason = stage_metadata_ok(report, preflight, "single-prompt", summary_path,
                                           root, order)
            window_rows = [row for row in report.get("rows", [])
                           if isinstance(row, dict) and row.get("window") == window]
            if not ok:
                orders[order] = {"present": True, "dataOk": False, "error": reason}
                continue
            if len(window_rows) != 2:
                orders[order] = {"present": True, "dataOk": False,
                                 "error": "expected exactly two rows"}
                continue
            expected = (False, True) if order == "AB" else (True, False)
            settings_ok = all(report.get(key) == window_rows[0].get(key)
                              for key in ("instruction", "maxTokens", "ringDepth"))
            if not settings_ok:
                orders[order] = {"present": True, "dataOk": False,
                                 "error": "report/row settings mismatch"}
                continue
            row_results = []
            for sequence, (row, candidate) in enumerate(zip(window_rows, expected)):
                if row.get("candidate") is not candidate:
                    row_results.append((False, "candidate order mismatch"))
                    continue
                row_results.append(validate_row(row, report, preflight, window, order,
                                                sequence, root))
            verdict = (report.get("verdict") or {}).get("windows", {}).get(window) or {}
            if (verdict.get("runsOk") is not True or verdict.get("resourcesOk") is not True
                    or verdict.get("answersEqual") is not True):
                row_results.append((False, "stage verdict data incomplete"))
            data_ok = all(item[0] for item in row_results)
            orders[order] = {"present": True, "dataOk": data_ok,
                             "errors": [reason for ok, reason in row_results if not ok],
                             "base": window_rows[0] if order == "AB" else window_rows[1],
                             "candidate": window_rows[1] if order == "AB" else window_rows[0],
                             "summary": str(summary_path), "runId": report.get("runId")}
            if data_ok:
                rows.extend(window_rows)
        if len(rows) != 4:
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "missing-or-incomplete-pairs"}
        if len({row["rawSetId"] for row in rows}) != 4:
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "duplicate-raw-set"}
        for name in ("answer", "config", "engine", "console", "resources", "provenance"):
            if len({norm_path(row["artifacts"][name]["path"]) for row in rows}) != 4:
                return {"window": window, "ok": False, "orders": orders,
                        "reason": "duplicate-%s-path" % name}
        if orders["AB"].get("runId") == orders["BA"].get("runId"):
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "AB/BA runId is not unique"}
        parity_keys = ("master", "chars", "instruction", "maxTokens", "ringDepth",
                       "promptSha256", "tokenIdsSha256", "promptTokens")
        if any(len({str(row[key]) for row in rows}) != 1 for key in parity_keys):
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "prompt/settings parity mismatch"}
        if not env_parity(rows):
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "env parity mismatch"}
        if len({str(row.get("answer")) for row in rows}) != 1 or not all(row.get("answer") for row in rows):
            return {"window": window, "ok": False, "orders": orders,
                    "reason": "answers are not exactly equal"}
        for order in ("AB", "BA"):
            if not resources_ok(orders[order]["base"], orders[order]["candidate"]):
                return {"window": window, "ok": False, "orders": orders,
                        "reason": "resources gate failed in %s" % order}
        base_rows = [row for row in rows if row.get("candidate") is False]
        cand_rows = [row for row in rows if row.get("candidate") is True]
        metrics = {}
        for key in ("prefillMs", "genMs", "promptTokens"):
            metrics[key] = {"base": median([float(row[key]) for row in base_rows]),
                            "candidate": median([float(row[key]) for row in cand_rows])}
        for key, numerator, denominator in (("pp", "promptTokens", "prefillMs"),
                                            ("tg", "generated", "genMs")):
            base_value = median([float(row[numerator]) / float(row[denominator]) * 1000
                                 for row in base_rows])
            cand_value = median([float(row[numerator]) / float(row[denominator]) * 1000
                                 for row in cand_rows])
            metrics[key] = {"base": base_value, "candidate": cand_value,
                            "deltaPct": (cand_value / base_value - 1) * 100}
        ok = metrics["pp"]["deltaPct"] >= -1 and metrics["tg"]["deltaPct"] >= -1
        return {"window": window, "ok": ok, "orders": orders, "median": metrics,
                "generated": [row["generated"] for row in rows], "decodeConclusive": True,
                "answersEqual": True, "promptParity": True, "profileParity": True,
                "envParity": True, "uniqueRawSets": True, "allOrderDataOk": True}
    except Exception as exc:  # noqa: BLE001 - partial evidence must produce ok=false
        return {"window": window, "ok": False, "orders": orders,
                "reason": "%s: %s" % (type(exc).__name__, exc)}


def stage_detail(stage: str, report: dict[str, object], preflight: dict[str, object],
                 summary_path: pathlib.Path, root: pathlib.Path) -> tuple[bool, str]:
    ok, reason = stage_metadata_ok(report, preflight, stage, summary_path, root)
    if not ok:
        return False, reason
    if report.get("ok") is not True:
        return False, "stage ok is not true"
    if stage == "correctness":
        candidate = report.get("candidate") or {}
        base = report.get("base") or {}
        lengths = {"extension": 25000, "edit": 25000, "regenerate": 24000, "branch": 19000}
        for name, length in lengths.items():
            row = candidate.get(name) or {}
            if row.get("resume") != 16384 or row.get("fresh") != length - 16384:
                return False, "correctness resume/fresh mismatch"
            if len(row.get("tokens") or []) != 32 or len((base.get(name) or {}).get("tokens") or []) != 32:
                return False, "correctness token count mismatch"
            if row.get("tokens") != (base.get(name) or {}).get("tokens"):
                return False, "correctness tokens differ"
    elif stage == "mtp2-resume":
        candidate = report.get("candidate") or {}
        if candidate.get("resume") != 16384 or candidate.get("fresh") != 8616:
            return False, "MTP2 resume/fresh mismatch"
        if candidate.get("tokens") != (report.get("base") or {}).get("tokens"):
            return False, "MTP2 tokens differ"
    elif stage == "cancel":
        cancelled = report.get("cancelled") or {}
        candidate = report.get("candidate") or {}
        processed = integer(cancelled.get("processed"))
        if cancelled.get("target") != 16384 or processed is None or not 16384 <= processed < 30000:
            return False, "cancel target/processed mismatch"
        if candidate.get("resume") != 16384 or candidate.get("fresh") != 13616:
            return False, "cancel resume/fresh mismatch"
        if " cancel " not in str(cancelled.get("done")):
            return False, "cancel finish missing"
        if cancelled.get("badm") != "BADM 1 0" or cancelled.get("tokens") != 0:
            return False, "cancel BADM/tokens mismatch"
        if candidate.get("tokens") != (report.get("cold") or {}).get("tokens"):
            return False, "cancel cold/resume tokens differ"
    elif stage == "batch-copy":
        candidate = report.get("copied") or {}
        if candidate.get("resume") != 16384 or candidate.get("fresh") != 3616:
            return False, "batch-copy resume/fresh mismatch"
        if candidate.get("tokens") != (report.get("solo") or {}).get("tokens"):
            return False, "batch-copy tokens differ"
    return True, ""


def long_detail(report: dict[str, object], preflight: dict[str, object],
                summary_path: pathlib.Path, root: pathlib.Path) -> tuple[bool, str]:
    ok, reason = stage_detail("long-dialog", report, preflight, summary_path, root)
    if not ok:
        return False, reason
    candidate = report.get("candidate") or {}
    base = report.get("base") or {}
    if candidate.get("resume") != 81920 or candidate.get("fresh") != 23080:
        return False, "long-dialog resume/fresh mismatch"
    if base.get("fresh") != 105000 or candidate.get("tokens") != base.get("tokens"):
        return False, "long-dialog tokens/fresh mismatch"
    reduction = number(report.get("ttftReductionPct"))
    if reduction is None or reduction < 20:
        return False, "long-dialog TTFT reduction < 20"
    return True, ""


def default_detail(report: dict[str, object], preflight: dict[str, object],
                   summary_path: pathlib.Path, root: pathlib.Path) -> tuple[bool, str]:
    ok, reason = stage_metadata_ok(report, preflight, "default-off-fallback", summary_path, root)
    if not ok:
        return False, reason
    if report.get("defaultOffOk") is not True or report.get("fullPrefillFallbackOk") is not True:
        return False, "default-off/fallback flags are not both true"
    records = report.get("records")
    if not isinstance(records, dict):
        return False, "default-off records missing"
    expected = {"baseDefault": (False, 0, None, 24000), "candidateDefault": (True, 0, 0, 24000),
                "baseShort": (False, 0, None, 7000), "candidateShort": (True, 1, 0, 7000)}
    for name, (candidate, prefix, resume, fresh) in expected.items():
        row = records.get(name)
        if not isinstance(row, dict):
            return False, "missing record: %s" % name
        if row.get("candidate") is not candidate or row.get("prefix") != prefix:
            return False, "record profile mismatch: %s" % name
        resume_ok = row.get("resume") in (None, 0) if name == "candidateDefault" else row.get("resume") == resume
        if not resume_ok or row.get("fresh") != fresh:
            return False, "record resume/fresh mismatch: %s" % name
        if len(row.get("tokens") or []) != 32 or not row.get("done") or number(row.get("ttft")) is None:
            return False, "record metrics mismatch: %s" % name
        artifact = row.get("engineArtifact")
        ok, reason = artifact_ok(artifact, root)
        if not ok:
            return False, "%s: %s" % (name, reason)
        if row.get("env", {}).get("STRATA_Q35_PREFIX_CACHE") != str(prefix):
            return False, "record env mismatch: %s" % name
    if records["baseDefault"].get("tokens") != records["candidateDefault"].get("tokens"):
        return False, "default-off tokens differ"
    if records["baseShort"].get("tokens") != records["candidateShort"].get("tokens"):
        return False, "fallback tokens differ"
    return True, ""


def _evaluate(root: pathlib.Path = ROOT, preflight: dict[str, object] | None = None) -> dict[str, object]:
    root = pathlib.Path(root)
    if preflight is None:
        preflight, error = safe_load(root / "preflight.json")
        if preflight is None:
            preflight = {}
    stages: dict[str, object] = {}
    for stage in FAST:
        path = root / f"summary-{stage}.json"
        report, error = safe_load(path)
        if report is None:
            stages[stage] = {"present": False, "ok": False, "error": error}
            continue
        ok, reason = stage_detail(stage, report, preflight, path, root)
        stages[stage] = {"present": True, "ok": ok, "error": reason, "report": report}
    default_path = root / "summary-default-off-fallback.json"
    default_report, default_error = safe_load(default_path)
    if default_report is None:
        stages["default-off-fallback"] = {"present": False, "ok": False, "error": default_error}
    else:
        ok, reason = default_detail(default_report, preflight, default_path, root)
        stages["default-off-fallback"] = {"present": True, "ok": ok, "error": reason,
                                          "report": default_report}
    long_path = root / "summary-long-dialog.json"
    long_report, long_error = safe_load(long_path)
    if long_report is None:
        stages["long-dialog"] = {"present": False, "ok": False, "error": long_error,
                                 "expectedResume": 81920, "expectedFresh": 23080}
    else:
        ok, reason = long_detail(long_report, preflight, long_path, root)
        stages["long-dialog"] = {"present": True, "ok": ok, "error": reason,
                                 "expectedResume": 81920, "expectedFresh": 23080,
                                 "report": long_report}
    singles = {window: single_window(window, dirs, root, preflight)
               for window, dirs in SINGLES.items()}
    runtime_ok = all(bool(stage["ok"]) for stage in stages.values()) and all(bool(row["ok"]) for row in singles.values())
    return {"taskId": "Q35-PREFIX-CACHE", "capturedAt": preflight.get("capturedAt"),
            "summarizedAt": datetime.datetime.now().astimezone().isoformat(),
            "candidate": preflight.get("candidate"), "baseline": preflight.get("baseline"),
            "harness": preflight.get("harness"), "ok": runtime_ok, "stages": stages,
            "singlePrompt": singles,
            "notRun": ["image same/different and cancel inside image: no vision fixtures",
                       "active batch decode/BSTOP/batch-MTP/sampled batch parity: baseline hybrid CPU illegal memory access",
                       "full engine sanitizer: baseline JIT NO_BINARY_FOR_GPU",
                       "N integration review and merge"]}


def evaluate(root: pathlib.Path = ROOT, preflight: dict[str, object] | None = None) -> dict[str, object]:
    try:
        return _evaluate(root, preflight)
    except Exception as exc:  # noqa: BLE001 - acceptance must fail closed
        return {"taskId": "Q35-PREFIX-CACHE", "ok": False, "stages": {}, "singlePrompt": {},
                "error": "%s: %s" % (type(exc).__name__, exc)}


def write_evidence(root: pathlib.Path) -> None:
    records = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "evidence-sha256.json":
            continue
        digest = sha256(path)
        if digest is None:
            continue
        records.append({"path": str(path.relative_to(root)), "bytes": path.stat().st_size,
                        "mtime": iso_time(path.stat().st_mtime), "sha256": digest})
    (root / "evidence-sha256.json").write_text(
        json.dumps({"files": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    report = evaluate()
    (ROOT / "runtime-summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Q35-PREFIX-CACHE — runtime acceptance 2026-11-27", "",
             "Вердикт: `%s`." % ("PASS" if report["ok"] else "INCOMPLETE_OR_FAIL"), "",
             "| Gate | Статус |", "|---|---|"]
    for stage, row in report["stages"].items():
        lines.append("| %s | %s |" % (stage, "PASS" if row["ok"] else "FAIL_OR_NOT_RUN"))
    for window, row in report["singlePrompt"].items():
        metrics = row.get("median") or {}
        pp = (metrics.get("pp") or {}).get("deltaPct")
        tg = (metrics.get("tg") or {}).get("deltaPct")
        pp_text = "%+.2f%%" % pp if isinstance(pp, (int, float)) else "n/a"
        tg_text = "%+.2f%%" % tg if isinstance(tg, (int, float)) else "n/a"
        lines.append("| single-%s-AB/BA | %s; pp %s; tg %s; generated %s |"
                     % (window, "PASS" if row["ok"] else "FAIL_OR_NOT_RUN", pp_text, tg_text,
                        row.get("generated", [])))
    lines.extend(["", "Merge запрещён до отдельного N integration review и разрешения пользователя.", ""])
    (ROOT / "runtime-summary.md").write_text("\n".join(lines), encoding="utf-8")
    write_evidence(ROOT)
    print(json.dumps({"ok": report["ok"], "stages": len(report["stages"]),
                      "windows": len(report["singlePrompt"])}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
