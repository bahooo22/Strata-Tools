"""Проверить pinned file:line и semantic completeness merge-profile v2."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO = Path(r"E:\tmp\upstream-merge-prep-2026-11-24")
ART = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-24_session\upstream-merge-prep")
REFS = {
    "ours": "311c9fc6147ad2f73eba6e8abde5120e6ea2092a",
    "upstream": "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6",
    "candidate": "cc195b909a1a6878a2a44bf9cabb1462e3d55d6a",
}


def line_at(ref: str, path: str, number: int) -> str:
    text = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{path}"], check=True,
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    return text.splitlines()[number - 1]


def main() -> int:
    profile = json.loads((ART / "merge-profile-v2.json").read_text(encoding="utf-8"))
    rows = profile["patches"]
    assert len(rows) == 18 and len({x["id"] for x in rows}) == 18
    for item in rows:
        for side in ("ours", "upstream"):
            actual = line_at(REFS[side], item[f"{side}Path"], item[f"{side}Line"])
            assert item[f"{side}Anchor"] in actual, (item["id"], side, item[f"{side}Line"], actual)
        actual = line_at(REFS["candidate"], item["candidatePath"], item["candidateLine"])
        assert item["oursAnchor"] in actual, (item["id"], "candidate", item["candidateLine"], actual)
        assert item["oursAlgorithm"] != item["upstreamAlgorithm"], item["id"]
        assert item["statusReviewed"] is True and item["statusEvidence"] and item["evidence"], item["id"]
        for evidence in item["evidence"]:
            subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", f"{REFS['candidate']}:{evidence}"], check=True)
        print(f"OK {item['id']}: ours={item['oursPath']}:{item['oursLine']} upstream={item['upstreamPath']}:{item['upstreamLine']} candidate={item['candidatePath']}:{item['candidateLine']}")
    print("PROFILE_V2_OK rows=18")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
