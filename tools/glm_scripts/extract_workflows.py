"""Print the sampler-relevant nodes of a ComfyUI workflow JSON (no dependencies)."""
import json
import sys

WANT = ("sampler", "scheduler", "guider", "cfg", "ltxv", "sigmas", "noise", "strength", "model")


def walk(obj, out):
    if isinstance(obj, dict):
        t = obj.get("type") or obj.get("class_type")
        w = obj.get("widgets_values")
        if t and w is not None:
            out.append((t, w))
        for v in obj.values():
            walk(v, out)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, out)


def main(path):
    data = json.load(open(path, encoding="utf-8"))
    out = []
    walk(data, out)
    for t, w in out:
        if any(k in t.lower() for k in WANT):
            print(f"{t}: {json.dumps(w, ensure_ascii=False)[:300]}")


if __name__ == "__main__":
    main(sys.argv[1])
