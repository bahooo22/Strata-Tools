"""Сводка по слотам реестра Workflow v3: гейт, артефакты с размерами, вердикты, ссылки на канон."""
import json
import os
import re
import sys

SANDBOX = "C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox"
DOCS = "C:/Projects/Strata-3060Ti/docs"
SEV = re.compile(r"\b([0-9a-f]{7,40})\b")


def resolve(rel):
    return os.path.join(SANDBOX, str(rel).replace("\\", "/"))


def main():
    state = json.load(open(SANDBOX + "/docs/workflow/state.json", encoding="utf-8"))
    tasks = state["tasks"]
    print("tasks:", len(tasks))
    for tid in sorted(tasks):
        t = tasks[tid]
        art = t.get("artifacts") or {}
        rv = (t.get("review") or {}).get("verdict")
        iv = (t.get("integration") or {}).get("verdict")
        print(f"{tid} gate={t.get('gate')} base={str(t.get('baseSha'))[:7]} review={rv} integ={iv}")
        for key in sorted(art):
            rec = art[key] or {}
            path = rec.get("path")
            full = resolve(path) if path else None
            size = os.path.getsize(full) if full and os.path.exists(full) else "MISS"
            hashes = ""
            if full and os.path.exists(full) and size != 0:
                try:
                    text = open(full, encoding="utf-8", errors="replace").read()
                except OSError:
                    text = ""
                hits = sorted({h[:7] for h in SEV.findall(text) if len(h) >= 7})
                hashes = " sha-refs:" + ",".join(hits[:8]) if hits else ""
            print(f"   {key:20s} {str(size):>8s} author={rec.get('author')} status={rec.get('status')}{hashes}")
    if "--canon" in sys.argv:
        head = os.popen(f'git -C "{DOCS}" rev-parse --short HEAD').read().strip()
        print("canon HEAD:", head)
        for name in sorted(os.listdir(DOCS)):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
