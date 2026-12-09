import json
import urllib.request
from collections import Counter
from pathlib import Path

API = "https://api.github.com"
HDRS = {"User-Agent": "fork-census", "Accept": "application/vnd.github+json"}
OUT = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-10-24_session")


def get(path):
    req = urllib.request.Request(API + path, headers=HDRS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


OUT.mkdir(parents=True, exist_ok=True)

upstream = get("/repos/Zagitta/gpu-unlock")
tip = get("/repos/Zagitta/gpu-unlock/branches/" + upstream["default_branch"])
forks = get("/repos/Zagitta/gpu-unlock/forks?per_page=100&sort=newest")
branches = get("/repos/Zagitta/gpu-unlock/branches?per_page=100")

# Даты апстримных вех: все коммиты апстрима дают известные pushed_at чистых форков.
log = get("/repos/Zagitta/gpu-unlock/commits?per_page=100")
upstream_dates = {c["commit"]["committer"]["date"] for c in log}

# Частота pushed_at: у зеркал он унаследован, поэтому повторяется.
freq = Counter(f["pushed_at"] for f in forks)
mirrors, candidates = [], []
for f in forks:
    d = {
        "full_name": f["full_name"],
        "created_at": f["created_at"],
        "pushed_at": f["pushed_at"],
        "language": f["language"],
        "default_branch": f["default_branch"],
        "description": f["description"],
        "forks": f["forks_count"],
        "stars": f["stargazers_count"],
    }
    same_as_upstream = f["pushed_at"] in upstream_dates or freq[f["pushed_at"]] >= 2
    (mirrors if same_as_upstream else candidates).append(d)

report = {
    "upstream": {
        "stars": upstream["stargazers_count"],
        "forks": upstream["forks_count"],
        "open_issues": upstream["open_issues_count"],
        "default_branch": upstream["default_branch"],
        "tip_sha": tip["commit"]["sha"],
        "tip_subject": tip["commit"]["commit"]["message"].splitlines()[0],
        "branches": [b["name"] for b in branches],
        "commit_dates": sorted(upstream_dates),
    },
    "received": len(forks),
    "mirror_count": len(mirrors),
    "candidate_count": len(candidates),
    "candidates": candidates,
    "mirrors": mirrors,
}
(OUT / "fork-census.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

print("форков получено:", len(forks), "| зеркал:", len(mirrors), "| кандидатов:", len(candidates))
for c in candidates:
    print("  ", c["pushed_at"], c["full_name"], "| lang", c["language"],
          "| branch", c["default_branch"], "|", (c["description"] or "")[:60])
print("отчёт:", OUT / "fork-census.json")
