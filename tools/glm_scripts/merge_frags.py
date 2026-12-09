import json, sys, collections

def od():
    return collections.OrderedDict()

def load(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=collections.OrderedDict)

def deep_merge(dst, src, path=''):
    conflicts = []
    for k, v in src.items():
        cur_path = f'{path}.{k}' if path else k
        if k not in dst:
            dst[k] = v
        elif isinstance(v, dict) and isinstance(dst[k], dict):
            conflicts += deep_merge(dst[k], v, cur_path)
        elif isinstance(v, dict) != isinstance(dst[k], dict):
            conflicts.append(cur_path)
        else:
            if str(dst[k]) != str(v):
                conflicts.append(f'{cur_path}: {dst[k]!r} vs {v!r}')
    return conflicts

def merge_all(catalog_path, frag_paths):
    data = load(catalog_path)
    all_conflicts = []
    added = 0
    for fp in frag_paths:
        frag = load(fp)
        before = set(json.dumps(data, sort_keys=True))
        all_conflicts += deep_merge(data, frag)
        added += 1
    with open(catalog_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(catalog_path, 'merged', added, 'fragments, conflicts:', len(all_conflicts))
    for c in all_conflicts:
        print('CONFLICT', c)
    return len(all_conflicts)

if __name__ == '__main__':
    print('usage: python merge_frags.py <catalog.json> <frag1.json> <frag2.json> ...')
    sys.exit(0)
