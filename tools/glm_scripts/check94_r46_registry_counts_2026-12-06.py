import json
import re
import subprocess

DOCS = r"C:/Projects/Strata-3060Ti/docs"


def work(name):
    with open(DOCS + "\\" + name, encoding="utf-8") as fh:
        return fh.read()


def head(name):
    return subprocess.run(["git", "show", "HEAD:" + name], capture_output=True,
                          cwd=DOCS).stdout.decode("utf-8", "replace")


def registry(txt):
    obj = json.loads(txt)
    tags = obj["tags"]
    first = next(iter(tags.values()))
    assign = 0
    keys = set()
    for path, val in tags.items():
        if isinstance(val, dict):
            items = val.get("tags", [])
        elif isinstance(val, list):
            items = [x if isinstance(x, str) else x.get("tag", "") for x in val]
        else:
            items = []
        assign += len(items)
        keys.update(items)
    return len(tags), len(obj["exempt"]), assign, len(keys), obj["updatedAt"], type(first).__name__


for label, txt in (("HEAD", head("article-tags.json")), ("WORK", work("article-tags.json"))):
    print("%s %s" % (label, registry(txt)))

for label, txt in (("HEAD", head("data.js")), ("WORK", work("data.js"))):
    m = re.search(r"window\.STRATA_TAGS\s*=\s*(\{.*?\});", txt, re.S)
    keys = len(json.loads(m.group(1))) if m else -1
    rows = len(re.findall(r'"path":\s*"', txt))
    tag_arrays = re.findall(r'"tags":\s*\[([^\]]*)\]', txt)
    nonempty = sum(1 for t in tag_arrays if t.strip())
    auto = len(re.findall(r'"origin":\s*"auto"', txt))
    print("%s data.js keys=%d path_rows=%d tag_arrays=%d nonempty=%d origin_auto=%d"
          % (label, keys, rows, len(tag_arrays), nonempty, auto))

rv = json.loads(work("article-tags.review.json"))
print("review keys:", sorted(rv.keys()))
for k, v in rv.items():
    print("  %s -> %s" % (k, (len(v) if isinstance(v, (list, dict)) else json.dumps(v, ensure_ascii=False)[:100])))
