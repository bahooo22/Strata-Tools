import json, subprocess, sys
sys.path.insert(0, r"E:\eXample\Documents\Source\Github\Qoder_i18n\tools")
import common

REPO = r"E:\eXample\Documents\Source\Github\Qoder_i18n"

def show(path):
    return json.loads(subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True,
                                     check=True, cwd=REPO).stdout.decode("utf-8"))

names = subprocess.run(["git", "ls-tree", "--name-only", "HEAD:dictionaries/parts"],
                       capture_output=True, check=True, cwd=REPO).stdout.decode().split()

def leaves(d, path=""):
    out = {}
    for k, v in d.items():
        p = f"{path}.{k}" if path else k
        if isinstance(v, dict):
            out.update(leaves(v, p))
        else:
            out[p] = v
    return out

head = show("dictionaries/ru.json")
for n in names:
    common.deep_merge(head, show("dictionaries/parts/" + n))
h = leaves(head)
now = leaves(common.load_ru())
print("HEAD ru leaves:", len(h), "groups:", len(head))
print("now  ru leaves:", len(now), "groups:", len(common.load_ru()))
added = sorted(set(now) - set(h))
print("added leaves:", len(added))
for k in added:
    print("  +", k)
