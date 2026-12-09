import hashlib, json, os, re, glob
GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
live = os.path.join(r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox", "docs/workflow/events.jsonl")
b = open(live, 'rb').read()
print('живой журнал:', live)
print('  записей(LF)', b.count(b'\n'), '| байт', len(b), '| CR', b.count(b'\r'), '| sha256', hashlib.sha256(b).hexdigest()[:12])
recs = [r for r in b.split(b'\n') if r.strip()]
print('  хвост (последние 4, поля без текста ноты):')
for r in recs[-4:]:
    d = json.loads(r)
    print('   ', d.get('time'), d.get('actor'), d.get('event'), d.get('verdict'), 'note_байт', len(d.get('note','').encode('utf-8')))
pat = re.compile(r"^events-backup-([A-Z]+)(\d+)(?:-(pre|post))?\.jsonl$")
rows = []
for p in glob.glob(os.path.join(GLM, '**', 'events-backup-*.jsonl'), recursive=True):
    m = pat.match(os.path.basename(p))
    if not m: continue
    bb = open(p, 'rb').read()
    rows.append((int(m.group(2)), m.group(1), m.group(3) or '', p, len(bb), hashlib.sha256(bb).hexdigest()[:12], bb == b, b.startswith(bb)))
rows.sort()
print('страховки >=440 записей:')
for r in rows[-12:]:
    print('   ', r[1]+str(r[0]) + ('-'+r[2] if r[2] else ''), '|', r[3].replace(GLM,'glm'), '|', r[4], 'Б |', r[5], '| равен живому:', r[6], '| префикс:', r[7])
print('максимальное число в имени:', rows[-1][0] if rows else 0)
