#!/usr/bin/env python3
"""nemo_split_layout.py - pure-move layout splits for engine/src/nemochonk monoliths.

Splits files into include parts <= LIMIT lines each. A part is a run of whole statements at a
declaration level of the file (namespace / struct / class bodies), never inside a function or
block body, an #if block, a multi-line comment/string or a preprocessor continuation. The entry
file gets one `#include "part"` line where the run was cut, so compiling the entry is equivalent
to the original text.

    python nemo_split_layout.py plan   <repo> <file>...       # print planned parts (no writes)
    python nemo_split_layout.py apply  <repo> <file>...       # write parts + rewrite the entry
    python nemo_split_layout.py verify <repo> <orig> <entry>  # byte-identical reconstruction gate
    python nemo_split_layout.py scan   <repo>                 # every nemochonk file > LIMIT lines
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LIMIT = 600
SEC_RE = re.compile(r'^\s*//\s*(?:=+|-+)\s*$')
SEC_TITLE_RE = re.compile(r'^\s*//\s*=*\s*\d+\.\s*(.+)$')
INC_RE = re.compile(r'^\s*#include\s+"([^"]+)"\s*$')


def scan(text: str):
    """can_after[k] = True when line k ends in a declaration area (cut allowed after it)."""
    n = len(text)
    can_after = {}
    line_no = 0
    par = brk = 0
    state = 'code'
    in_pp = False
    cont = False
    stack = []          # 'ns' | 'struct' | 'block'
    sig = ''            # text since the last ; { }
    last_sig = ''       # last significant character (outside comments/strings)
    i = 0
    while i < n:
        c = text[i]
        if c == '\n':
            decl_ok = all(ctx != 'block' for ctx in stack)
            stmt_ok = (not decl_ok) and last_sig == '}'
            can_after[line_no] = (state == 'code' and par == 0 and brk == 0 and not cont and not in_pp
                                  and (decl_ok or stmt_ok))
            line_no += 1
            cont = False
            in_pp = False
            i += 1
            continue
        if state == 'block':
            if c == '*' and i + 1 < n and text[i + 1] == '/':
                state = 'code'
                i += 2
                continue
            i += 1
            continue
        if state == 'str':
            if c == '\\' and i + 1 < n:
                i += 2
                continue
            if c == '"':
                state = 'code'
                sig = (sig + ' "" ')[-400:]
            i += 1
            continue
        if state == 'chr':
            if c == '\\' and i + 1 < n:
                i += 2
                continue
            if c == "'":
                state = 'code'
                sig = (sig + " '' ")[-400:]
            i += 1
            continue
        if in_pp:
            if c == '\\' and i + 1 < n and text[i + 1] in '\r\n':
                cont = True
                if text[i + 1] == '\r':
                    i += 1
                i += 1
                continue
            if c == '\n':
                in_pp = False
            i += 1
            continue
        if c == '#' and (i == 0 or text[i - 1] in '\r\n'):
            in_pp = True
            i += 1
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            i = n if j < 0 else j
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '*':
            state = 'block'
            i += 2
            continue
        if c == '"':
            state = 'str'
            i += 1
            continue
        if c == "'":
            state = 'chr'
            i += 1
            continue
        if c == '{':
            hdr = ' '.join(sig.split())
            words = hdr.split()
            if 'namespace' in words or hdr.endswith('extern "C"'):
                ctx = 'ns'
            elif any(w in words for w in ('struct', 'class', 'union', 'enum')) and ')' not in hdr:
                ctx = 'struct'
            else:
                ctx = 'block'
            stack.append(ctx)
            sig = ''
            last_sig = '{'
        elif c == '}':
            if stack:
                stack.pop()
            sig = ''
            last_sig = '}'
        elif c == ';':
            sig = ''
            last_sig = ';'
        elif c == '(':
            par += 1
            sig = (sig + '(')[-400:]
            last_sig = '('
        elif c == ')':
            par -= 1
            sig = (sig + ')')[-400:]
            last_sig = ')'
        elif c == '[':
            brk += 1
            sig = (sig + '[')[-400:]
            last_sig = '['
        elif c == ']':
            brk -= 1
            sig = (sig + ']')[-400:]
            last_sig = ']'
        else:
            if c in ' \t':
                sig = (sig + ' ')[-400:]
            elif c not in '\r\n':
                sig = (sig + c)[-400:]
                last_sig = c
        i += 1
    decl_ok = all(ctx != 'block' for ctx in stack)
    can_after[line_no] = (state == 'code' and par == 0 and brk == 0 and not in_pp
                          and (decl_ok or last_sig == '}'))
    return can_after


def pp_depths(lines):
    """pp_depth_after_line[idx] - open #if blocks after line idx (0-based)."""
    p = 0
    out = [0] * (len(lines) + 1)
    inb = False
    for idx, s in enumerate(lines):
        t = s.strip()
        if not inb and t.startswith('#'):
            m = re.match(r'#\s*(\w+)', t)
            w = m.group(1) if m else ''
            if w in ('if', 'ifdef', 'ifndef'):
                p += 1
            elif w == 'endif':
                p -= 1
        if '/*' in s and '*/' not in s[s.find('/*') + 2:]:
            inb = True
        elif inb and '*/' in s:
            inb = False
        out[idx + 1] = p
    return out


def split_file(path: Path, limit: int = LIMIT):
    with open(path, 'r', encoding='utf-8', newline='') as fh:
        raw = fh.read()
    lines = raw.splitlines(keepends=True)
    can_after = scan(raw)
    ppd = pp_depths(lines)
    nlines = len(lines)
    valid = [k for k in range(len(lines)) if can_after.get(k, False) and ppd[k + 1] == 0]
    # a cut must not split `} else` / `} catch` / `} while` / join with the next closing brace
    follow_bad = ('else', 'catch', 'while', 'finally')
    def ok_next(k):
        j = k + 1
        while j < nlines and not lines[j].strip():
            j += 1
        if j >= nlines:
            return True
        t = lines[j].lstrip()
        if t.startswith('}') or t.startswith('),'):
            return False
        for w in follow_bad:
            if t.startswith(w) and (len(t) == len(w) or not (t[len(w)].isalnum() or t[len(w)] == '_')):
                return False
        return True
    valid = [k for k in valid if ok_next(k)]
    if not valid:
        return [], lines, raw
    valid_set = set(valid)
    stem = path.stem
    cuts = []
    start = 0
    nlines = len(lines)
    while nlines - start > limit:
        hi = min(start + limit - 1, nlines - 1)
        cands = [k for k in range(start, hi + 1) if k in valid_set and k >= start + 20]
        if not cands:
            raise SystemExit(f'{path}: no valid cut between lines {start + 1} and {hi + 1}')
        pref = []
        for k in cands:
            if k + 1 < nlines:
                nxt = lines[k + 1].strip()
                if SEC_RE.match(nxt) and k - start >= int(limit * 0.5):
                    pref.append(k)
        k = pref[-1] if pref else cands[-1]
        cuts.append((start, k))
        start = k + 1
    # keep the include guard (#pragma once) in the entry file, before the first part include
    if cuts and cuts[0][0] == 0:
        e0 = cuts[0][1]
        guard = -1
        for p in range(0, min(e0 + 1, 60)):
            if lines[p].strip() == '#pragma once':
                guard = p
                break
        if guard >= 0:
            cuts[0] = (guard + 1, e0)
    used = set()
    out_parts = []
    for idx, (s, e) in enumerate(cuts):
        slug = ''
        for j in range(e + 1, min(e + 4, nlines)):
            m = SEC_TITLE_RE.match(lines[j])
            if m:
                slugs = re.sub(r'[^a-z0-9]+', '_', m.group(1).lower()).strip('_')
                words = slugs.split('_')[:3]
                slug = '_'.join(w for w in words if w)[:28].strip('_')
                break
            if lines[j].strip() and not SEC_RE.match(lines[j].strip()):
                break
        base_name = f'{stem}_{slug}' if slug else f'{stem}_part{idx + 1:02d}'
        name = base_name + '.cuh'
        q = 2
        while name in used or (path.parent / name).exists():
            name = f'{base_name}_{q}.cuh'
            q += 1
        used.add(name)
        out_parts.append((name, lines[s:e + 1]))
    entry = []
    prev = 0
    nl = '\r\n' if '\r\n' in raw else '\n'
    for (s, e), (name, _pl) in zip(cuts, out_parts):
        entry.extend(lines[prev:s])
        entry.append(f'#include "{name}"{nl}')
        prev = e + 1
    entry.extend(lines[prev:])
    return out_parts, entry, raw


def reconstruct(entry: Path) -> str:
    with open(entry, 'r', encoding='utf-8', newline='') as fh:
        text = fh.read()
    out = []
    for s in text.splitlines(keepends=True):
        m = INC_RE.match(s)
        if m and (entry.parent / m.group(1)).exists():
            with open(entry.parent / m.group(1), 'r', encoding='utf-8', newline='') as fh:
                out.append(fh.read())
        else:
            out.append(s)
    return ''.join(out)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    mode = argv[1]
    repo = Path(argv[2])
    if mode in ('plan', 'apply'):
        files = [Path(a) if Path(a).is_absolute() else repo / a for a in argv[3:]]
        for f in files:
            parts, entry, raw = split_file(f)
            if not parts:
                print(f'{f}: no splits ({len(raw.splitlines())} lines)')
                continue
            if mode == 'plan':
                print(f'{f}: {len(raw.splitlines())} -> {len(parts)} parts:',
                      ', '.join(f'{nm}({len(pl)})' for nm, pl in parts))
                continue
            for nm, pl in parts:
                txt = ''.join(pl)
                (f.parent / nm).write_bytes(txt.encode('utf-8'))
            f.write_bytes(''.join(entry).encode('utf-8'))
            print(f'{f}: {len(raw.splitlines())} -> entry {len(entry)} lines + {len(parts)} parts:',
                  ', '.join(f'{nm}({len(pl)})' for nm, pl in parts))
    elif mode == 'verify':
        orig = Path(argv[3]) if Path(argv[3]).is_absolute() else repo / argv[3]
        entry = Path(argv[4]) if Path(argv[4]).is_absolute() else repo / argv[4]
        a = orig.read_bytes()
        b = reconstruct(entry).encode('utf-8')
        if a == b:
            print(f'RECONSTRUCT OK {entry} == {orig} ({len(a)} bytes)')
            return 0
        print(f'RECONSTRUCT MISMATCH {entry} vs {orig}: {len(a)} vs {len(b)} bytes')
        return 1
    elif mode == 'scan':
        for f in sorted(repo.rglob('*')):
            if f.suffix in ('.cu', '.cuh', '.cpp', '.hpp', '.h', '.inc') and 'third_party' not in f.parts:
                n = len(f.read_bytes().split(b'\n'))
                if n > LIMIT:
                    print(f'{n:6d} {f.relative_to(repo)}')
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
