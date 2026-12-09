"""Сверка цифр тела коммита группы 2: снимок из HEAD против рабочего дерева."""
import json
import re
import subprocess
import sys

FILES = [
    "article-tags.json",
    "tag-migration-report.json",
    "manifest.js",
    "data.js",
]


def head_text(name):
    out = subprocess.run(["git", "show", "HEAD:" + name], capture_output=True,
                         cwd=r"C:/Projects/Strata-3060Ti/docs")
    return out.stdout.decode("utf-8", "replace")


def work_text(name):
    with open(r"C:/Projects/Strata-3060Ti/docs" + "\\" + name, encoding="utf-8") as fh:
        return fh.read()


def report_stats(text):
    rep = json.loads(text)
    reg = json.loads(head_text("article-tags.json") if rep is None else rep and "{}")
    return rep


def summarize(label, text):
    rep = json.loads(text)
    reg = rep.get("registry") or rep
    keys = list(rep.keys())
    print("[%s] top-keys=%s" % (label, ",".join(sorted(keys))[:220]))
    for key in ("assignments", "auto", "inherited", "manual", "singleSourceOnly",
                "overCap", "over-cap", "single-source-only", "entries", "documents",
                "autoDocuments", "records", "updatedAt", "updated_at"):
        for path, val in walk(rep, key):
            print("   %s = %s   (%s)" % (path, val, label))


def walk(obj, key, prefix=""):
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = prefix + "/" + k
            if k == key:
                found.append((p, v))
            if isinstance(v, (dict, list)) and len(str(v)) < 500:
                found.extend(walk(v, key, p))
            elif isinstance(v, dict):
                found.extend(walk(v, key, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:2]):
            found.extend(walk(v, key, prefix + "[%d]" % i))
    return found


if __name__ == "__main__":
    which = sys.argv[1]
    for name in FILES:
        for src, getter in (("HEAD", head_text), ("WORK", work_text)):
            if src == "HEAD" and which == "work":
                continue
            try:
                txt = getter(name)
            except Exception as exc:
                print("%s %s: ERROR %s" % (src, name, exc))
                continue
            print("=== %s %s len=%d" % (src, name, len(txt)))
            if name.endswith(".json"):
                try:
                    obj = json.loads(txt)
                except Exception as exc:
                    print("   not json: %s" % exc)
                    continue
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if isinstance(v, (int, str, float)) or (isinstance(v, dict) and len(v) < 40):
                            print("   %s = %s" % (k, json.dumps(v, ensure_ascii=False)[:300]))
                        else:
                            print("   %s : %s len=%d" % (k, type(v).__name__, len(v)))
            else:
                for pat in (r"STRATA_TAGS\s*=\s*\{", r"generated[^,\n]{0,60}", r"updatedAt[^,\n]{0,60}"):
                    for m in re.finditer(pat, txt):
                        print("   re %r -> %s" % (pat, m.group(0)[:120]))
                        break
