import io, json, collections

F = "C:/Projects/Strata-3060Ti/tmp/log2md-big/inbox/qoder-all-log-167/.qoder/logs/sessions/E--eXample-Documents-Source-Github-Fork-gpu-unlock/211f8688-a11f-4b8f-ba1c-23d9f6b9a227/segments/2026-11-13T09-26-30-616+03-00-br8ing-p36152.jsonl"
want = ["model.response.completed", "tool.requested", "loop.iteration.started",
        "session.phase.started", "permission.resolved", "attachment.generator.finished"]
seen = {}
keycount = collections.Counter()
longest = (0, None)
with io.open(F, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        t = rec.get("type")
        d = rec.get("data")
        if isinstance(d, dict):
            keycount[(t, tuple(sorted(d)[:6]))] += 1
        if t in want and t not in seen:
            seen[t] = rec
        if len(line) > longest[0]:
            longest = (len(line), t)
for t in want:
    r = seen.get(t)
    if not r:
        print("%s: НЕ ВСТРЕТИЛСЯ" % t); continue
    d = r.get("data")
    ks = sorted(d) if isinstance(d, dict) else type(d).__name__
    blob = json.dumps(d, ensure_ascii=False)[:230] if d is not None else "null"
    print("== %s | ключи data: %s" % (t, ks))
    print("   ", blob.replace("\n", "\n"))
print("самая длинная строка: %d Б, тип %s" % longest)
print("топ форм data:")
for (t, ks), n in keycount.most_common(6):
    print("  %-28s %s -> %d" % (t, list(ks), n))
