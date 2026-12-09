#!/usr/bin/env python3
"""Раунд 8: #31850 после 70d6f1b06 (head/mergeable/commits/files + newline в тесте через contents),
mergeable трёх Strata-PR."""
import base64
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    base = "https://api.github.com/repos/ggml-org/llama.cpp"
    p = get(base + "/pulls/31850")
    out["pr_31850"] = {
        "head_sha": p.get("head", {}).get("sha"), "head_ref": p.get("head", {}).get("ref"),
        "draft": p.get("draft"), "state": p.get("state"), "mergeable": p.get("mergeable"),
        "mergeable_state": p.get("mergeable_state"),
    }
    out["commits_31850"] = [{"sha": c.get("sha"), "message": c.get("commit", {}).get("message", "")[:70]}
                            for c in get(base + "/pulls/31850/commits?per_page=100")]
    out["files_31850"] = [{"filename": f.get("filename"), "additions": f.get("additions"),
                           "deletions": f.get("deletions")} for f in get(base + "/pulls/31850/files?per_page=100")]
    sha = p.get("head", {}).get("sha")
    try:
        cr = get(base + "/commits/" + sha + "/check-runs?per_page=100")
        out["check_runs_31850"] = [{"name": c.get("name"), "status": c.get("status"),
                                    "conclusion": c.get("conclusion")} for c in cr.get("check_runs", [])]
    except Exception as e:
        out["check_runs_error"] = str(e)
    # финальный newline в тесте через contents (на head sha)
    try:
        c = get(base + "/contents/tests/test-cuda-upload-stream.cpp?ref=" + sha)
        raw = base64.b64decode(c.get("content", ""))
        out["test_file"] = {"size": len(raw), "final_newline": raw.endswith(b"\n"),
                            "crlf": raw.count(b"\r\n"), "trailing_ws_lines":
                            sum(1 for l in raw.split(b"\n") if l.rstrip() != l)}
    except Exception as e:
        out["test_file_error"] = str(e)
    for n in (5466, 5467, 5468):
        pp = get("https://api.github.com/repos/Niko1221/Strata/pulls/" + str(n))
        out["strata_" + str(n)] = {"mergeable": pp.get("mergeable"),
                                   "mergeable_state": pp.get("mergeable_state"),
                                   "head_sha": pp.get("head", {}).get("sha"), "draft": pp.get("draft")}
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()