from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/prefix-runtime")
CANDIDATE = pathlib.Path(r"E:/tmp/cand-q35-prefix-boundary")
MAIN = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(repo: pathlib.Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], text=True, encoding="utf-8",
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return result.stdout.strip()


def main() -> int:
    summary = json.loads((ROOT / "runtime-summary.json").read_text(encoding="utf-8"))
    if summary.get("ok") is not True:
        raise RuntimeError("runtime summary is not PASS")
    candidate_status = git(CANDIDATE, "status", "--porcelain=v1")
    main_status = git(MAIN, "status", "--porcelain=v1")
    docs_status = git(DOCS, "status", "--porcelain=v1")
    if candidate_status or main_status or docs_status:
        raise RuntimeError("repository is dirty before attestation")
    report = {
        "capturedAt": datetime.datetime.now().astimezone().isoformat(),
        "taskId": "Q35-PREFIX-CACHE",
        "status": "RUNTIME_ACCEPTED_PENDING_N_INTEGRATION",
        "runtimeOk": True,
        "candidate": {"path": str(CANDIDATE), "head": git(CANDIDATE, "rev-parse", "HEAD"),
                      "branch": git(CANDIDATE, "branch", "--show-current"), "clean": True},
        "main": {"head": git(MAIN, "rev-parse", "HEAD"), "clean": True, "changedByRuntime": False},
        "docs": {"head": git(DOCS, "rev-parse", "HEAD"), "clean": True},
        "executables": {
            "candidate": {"path": "F:/tmp/q35-prefix-boundary-build/strata-q36.exe",
                          "sha256": sha256(pathlib.Path(r"F:/tmp/q35-prefix-boundary-build/strata-q36.exe"))},
            "baseline": {"path": "F:/tmp/q35-hybrid-base-build/strata-q36.exe",
                         "sha256": sha256(pathlib.Path(r"F:/tmp/q35-hybrid-base-build/strata-q36.exe"))},
        },
        "harness": {
            "gateSha256": sha256(SCRIPTS / "q35_prefix_cache_gate_2026-11-26.py"),
            "runOneSha256": sha256(SCRIPTS / "run_one_160k_2026-11-20.py"),
            "summarizerSha256": sha256(SCRIPTS / "summarize_q35_prefix_runtime_2026-11-27.py"),
        },
        "summarySha256": sha256(ROOT / "runtime-summary.json"),
        "notRun": summary.get("notRun", []),
        "merge": "forbidden-until-N-integration-review-and-user-authorization",
    }
    (ROOT / "runtime-attestation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "status": report["status"], "candidateHead": report["candidate"]["head"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
