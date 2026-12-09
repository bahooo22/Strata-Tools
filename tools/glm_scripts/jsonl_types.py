import collections, io, json, os

ROOT = "C:/Projects/Strata-3060Ti/tmp/log2md-dryrun"
found = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    if os.path.basename(dirpath) != "segments":
        continue
    for fn in filenames:
        if fn.endswith(".jsonl"):
            found.append(os.path.join(dirpath, fn))
found.sort(key=os.path.getsize)
print("файлов segments/*.jsonl: %d, байт: %d" % (len(found), sum(os.path.getsize(f) for f in found)))
pick = found[:1] + found[len(found)//2:len(found)//2+1] + found[-1:]
tot = collections.Counter()
btypes = collections.Counter()
for f in pick:
    c = collections.Counter()
    n = 0
    with io.open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            n += 1
            try:
                rec = json.loads(line)
            except Exception:
                c["<не json>"] += 1
                continue
            c[str(rec.get("type", "<без type>"))] += 1
            d = rec.get("data")
            if isinstance(d, dict):
                btypes["data." + str(d.get("type") or d.get("kind") or "<без>")] += 1
    print("%s размер=%d строк=%d" % (os.path.basename(f)[:44], os.path.getsize(f), n), flush=True)
    for k, v in c.most_common(8):
        print("   %-34s %d" % (k, v))
    tot.update(c)
print("=== всего по выборке ===")
for k, v in tot.most_common(16):
    print("%-36s %d" % (k, v))
print("=== data.type ===")
for k, v in btypes.most_common(14):
    print("%-40s %d" % (k, v))
