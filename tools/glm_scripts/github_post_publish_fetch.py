#!/usr/bin/env python3
"""Раунд 7: приёмка публикации PR #5466/#5467/#5468 (Strata) и #31850 (llama.cpp) + issues + CI."""
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def pr(repo, n):
    base = "https://api.github.com/repos/" + repo
    p = get(base + "/pulls/" + str(n))
    out = {
        "number": p.get("number"), "title": p.get("title"), "state": p.get("state"),
        "draft": p.get("draft"), "merged": p.get("merged"),
        "mergeable_state": p.get("mergeable_state"), "mergeable": p.get("mergeable"),
        "head_ref": p.get("head", {}).get("ref"), "head_sha": p.get("head", {}).get("sha"),
        "head_repo": (p.get("head", {}).get("repo") or {}).get("full_name"),
        "base_ref": p.get("base", {}).get("ref"),
        "body": p.get("body"), "html_url": p.get("html_url"),
    }
    out["files"] = [{"filename": f.get("filename"), "additions": f.get("additions"),
                     "deletions": f.get("deletions")} for f in get(base + "/pulls/" + str(n) + "/files?per_page=100")]
    out["commits"] = [{"sha": c.get("sha"), "message": c.get("commit", {}).get("message", "")[:80]}
                      for c in get(base + "/pulls/" + str(n) + "/commits?per_page=100")]
    sha = p.get("head", {}).get("sha")
    try:
        cr = get(base + "/commits/" + sha + "/check-runs?per_page=100")
        out["check_runs"] = [{"name": c.get("name"), "status": c.get("status"),
                              "conclusion": c.get("conclusion")} for c in cr.get("check_runs", [])]
    except Exception as e:
        out["check_runs_error"] = str(e)
    try:
        st = get(base + "/commits/" + sha + "/status")
        out["status_state"] = st.get("state")
        out["statuses"] = [{"context": s.get("context"), "state": s.get("state")} for s in st.get("statuses", [])]
    except Exception as e:
        out["status_error"] = str(e)
    return out


def main():
    out = {}
    out["strata_5466"] = pr("Niko1221/Strata", 5466)
    out["strata_5467"] = pr("Niko1221/Strata", 5467)
    out["strata_5468"] = pr("Niko1221/Strata", 5468)
    out["llama_31850"] = pr("ggml-org/llama.cpp", 31850)
    for n in (5464, 5465):
        try:
            i = get("https://api.github.com/repos/Niko1221/Strata/issues/" + str(n))
            out["issue_" + str(n)] = {"number": i.get("number"), "title": i.get("title"),
                                      "state": i.get("state"), "html_url": i.get("html_url")}
        except Exception as e:
            out["issue_" + str(n) + "_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()